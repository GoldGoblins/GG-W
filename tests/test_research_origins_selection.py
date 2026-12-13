"""Whole13.25/13.36: exact origins and frozen Qt selection through SQLite/CLI."""
from __future__ import annotations
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch
from PySide6.QtCore import QUrl,Qt,QPointF
from PySide6.QtQml import QQmlEngine,QQmlComponent
from PySide6.QtQuick import QQuickWindow
from PySide6.QtTest import QTest
from tests import test_research_evidence_review as previous
from backend import research_desk as desk,research_workbench as wb,research_evidence as evidence

PROJECT=Path(__file__).resolve().parents[1]
variant=previous.variant
find=previous.find
MEASUREMENTS=[]


class OriginsSelectionTests(previous.EvidenceReviewTests):
    def claim(self,task='origin-task'):
        return wb.create_claim(task,'The result is five; source independence needs review.')['claim_id']

    def cited(self,claim,source,body='🙂 result = 5; independently inspect the conditions.',session='origin-session',quote='result = 5'):
        observed=wb.observe(session,source,body,title=source)
        citation=wb.cite_claim(claim,session,observed['observation_id'],quote,offset=body.index(quote))
        return observed,citation['citation_id']

    def link(self,claim,child,relation,parent='',note='Explicit retained-source declaration, not verified truth.'):
        return wb.relate_citations(claim,child,relation,parent,note)

    def test_primary_mirrors_quotes_revisions_derivation_and_real_control_remain_distinct(self):
        claim=self.claim();values=[]
        for name in ('primary','mirror','quotation','revision','derivation','unknown'):
            values.append(self.cited(claim,'local/'+name+'.txt'))
        control=self.cited(claim,'own/calculation.py',body='Own calculation: result = '+str(sum([2,3]))+'; method adds two and three.')
        first,mirror,quote,revision,derived,unknown=[v[1] for v in values]
        self.link(claim,first,'PRIMARY')
        for child,kind,parent in ((mirror,'MIRROR',first),(quote,'QUOTES',mirror),(revision,'REVISION_OF',first),
                                  (derived,'DERIVED_FROM',mirror),(control[1],'INDEPENDENT_CHECK',first),
                                  (derived,'DERIVED_FROM',control[1])):
            self.link(claim,child,kind,parent)
        view=wb.source_lineage(claim)
        self.assertEqual(view['citations'],7);self.assertEqual(view['known_origin_groups'],2);self.assertEqual(view['unknown_origin_nodes'],1)
        self.assertEqual(len(view['independent_controls']),1);self.assertFalse(view['verified']);self.assertEqual(view['authority'],'NONE')
        assignment=next(a for a in view['assignments'] if a['citation_id']==derived)
        self.assertEqual(len(assignment['origin_groups']),2)
        self.assertTrue(next(a for a in view['assignments'] if a['citation_id']==unknown)['unknown_origin'])
        self.assertIn('result = 5',wb.evidence_review(claim)['groups']['SUPPORTS'][0]['quote'])
        self.assertFalse(wb.evidence_review(claim)['verified'])

    def test_same_exact_read_two_citations_one_origin_unknown_reads_not_invented(self):
        claim=self.claim();observed,first=self.cited(claim,'one.txt')
        second=wb.cite_claim(claim,observed['session'],observed['observation_id'],'conditions.',offset=observed.get('offset',0)+len('🙂 result = 5; independently inspect the '))['citation_id']
        before=wb.source_lineage(claim);self.assertEqual(before['known_origin_groups'],0);self.assertEqual(before['unknown_origin_nodes'],1)
        self.link(claim,first,'PRIMARY');view=wb.source_lineage(claim)
        self.assertEqual(view['known_origin_groups'],1);self.assertEqual(set(view['origin_groups'][0]['citations']),{first,second})
        body='Own calculation: result = 5; method uses addition.'
        control,control_first=self.cited(claim,'own/calculation.py',body=body)
        control_second=wb.cite_claim(claim,control['session'],control['observation_id'],'method uses addition.',offset=body.index('method'))['citation_id']
        self.link(claim,control_first,'INDEPENDENT_CHECK',first);self.link(claim,control_second,'INDEPENDENT_CHECK',first)
        view=wb.source_lineage(claim);self.assertEqual(view['citations'],4);self.assertEqual(view['known_origin_groups'],2)
        self.assertEqual(len(view['independent_controls']),1);self.assertEqual(set(view['independent_controls'][0]['citations']),{control_first,control_second})

    def test_cycles_cross_claim_roots_same_origin_control_and_mutation_rejected(self):
        claim=self.claim();a=self.cited(claim,'a.txt')[1];b=self.cited(claim,'b.txt')[1];c=self.cited(claim,'c.txt')[1]
        self.link(claim,a,'QUOTES',b);self.link(claim,b,'DERIVED_FROM',c)
        with self.assertRaisesRegex(ValueError,'ORIGIN_CYCLE'):self.link(claim,c,'MIRROR',a)
        with self.assertRaisesRegex(ValueError,'ORIGIN_ROOT_HAS_PARENT'):self.link(claim,a,'PRIMARY')
        self.link(claim,c,'PRIMARY')
        with self.assertRaisesRegex(ValueError,'ORIGIN_ROOT_HAS_PARENT'):self.link(claim,c,'REVISION_OF',b)
        with self.assertRaisesRegex(ValueError,'ORIGIN_LINK_IMMUTABLE'):self.link(claim,c,'PRIMARY',note='Changed history')
        other=self.cited(self.claim('foreign-task'),'foreign.txt')[1]
        with self.assertRaisesRegex(ValueError,'ORIGIN_EXACT_CITATION_REQUIRED'):self.link(claim,a,'MIRROR',other)
        same=self.cited(claim,'a.txt',body='Other retained read: result = 5')[1]
        with self.assertRaisesRegex(ValueError,'ORIGIN_INDEPENDENT_SOURCE_REQUIRED'):self.link(claim,same,'INDEPENDENT_CHECK',a)
        self.assertEqual(wb.source_lineage(claim)['known_origin_groups'],1)

    def test_changed_session_revision_body_and_tampered_link_keep_history_untrusted(self):
        claim=self.claim();original,first=self.cited(claim,'primary.txt');mirror,second=self.cited(claim,'mirror.txt')
        self.link(claim,first,'PRIMARY');self.link(claim,second,'MIRROR',first)
        saved=wb.source_lineage(claim);self.assertEqual(saved['known_origin_groups'],1)
        wb.observe(original['session'],'primary.txt','Later different original at same address.')
        self.assertEqual(wb.source_lineage(claim)['known_origin_groups'],1)
        with wb._db() as db:db.execute('UPDATE wb_observations SET session=? WHERE id=?',('wrong-session',original['observation_id']))
        broken=wb.source_lineage(claim);self.assertEqual(broken['known_origin_groups'],0)
        self.assertEqual(len(broken['links']),2);self.assertTrue(all(v['state']=='STALE_DECLARATION' for v in broken['links']))
        self.assertIn('result = 5',wb.evidence_review(claim)['groups']['SUPPORTS'][0]['quote'])
        with self.assertRaisesRegex(ValueError,'ORIGIN_EXACT_CITATION_REQUIRED'):self.link(claim,first,'PRIMARY')

    def test_context_and_version_enforced_for_duplicate_unicode_quotes(self):
        claim=self.claim();body='🙂 First: same quote. Later: same quote. End.'
        source=wb.observe('quote-session','same.txt',body);position=body.rfind('same quote');quote='same quote'
        args=dict(claim_id=claim,session=source['session'],observation_id=source['observation_id'],quote=quote,offset=position,
            expected_version=source['version'],context_before=body[:position],context_after=body[position+len(quote):])
        self.assertEqual(wb.cite_claim(**args)['status'],'CITATION_RECORDED')
        with self.assertRaisesRegex(ValueError,'CITATION_CONTEXT_CHANGED'):wb.cite_claim(**dict(args,offset=body.index(quote)))
        with self.assertRaisesRegex(ValueError,'CITATION_VERSION_CHANGED'):wb.cite_claim(**dict(args,expected_version='wrong'))
        with self.assertRaisesRegex(ValueError,'AMBIGUOUS_QUOTE_REQUIRE_OFFSET'):wb.cite_claim(**dict(args,offset=None))
        with self.assertRaisesRegex(ValueError,'OBSERVATION_NOT_FOUND'):wb.cite_claim(**dict(args,session='other-session'))
        with self.assertRaisesRegex(ValueError,'CITATION_VERSION_INVALID'):wb.cite_claim(**dict(args,expected_version=False))

    def test_origin_quota_is_explicit_and_retains_prior_link(self):
        claim=self.claim();_,first=self.cited(claim,'primary.txt');_,second=self.cited(claim,'mirror.txt')
        self.link(claim,first,'PRIMARY')
        with patch.object(evidence,'MAX_ORIGIN_LINKS',1):
            with self.assertRaisesRegex(ValueError,'ORIGIN_LINK_LIMIT'):self.link(claim,second,'MIRROR',first)
        view=wb.source_lineage(claim);self.assertEqual(len(view['links']),1);self.assertEqual(view['known_origin_groups'],1)

    def cli(self,operation,args):
        env=os.environ.copy();env['GG_RESEARCH_DESK_ROOT']=str(desk.ROOT)
        result=subprocess.run([sys.executable,'-X','utf8','-B',str(PROJECT/'gg-research'),'workbench',operation],
            input=json.dumps(args),cwd=PROJECT,env=env,capture_output=True,text=True,encoding='utf-8',timeout=15)
        self.assertEqual(result.returncode,0,result.stderr);return json.loads(result.stdout)

    def test_actual_cli_write_and_fresh_process_reopen_preserve_origin_identity(self):
        claim=self.claim();_,first=self.cited(claim,'first.txt');_,second=self.cited(claim,'mirror.txt')
        self.assertEqual(self.cli('relate_citations',dict(claim_id=claim,child=first,relation='PRIMARY',note='Declared first source'))['status'],'ORIGIN_LINK_RECORDED')
        self.cli('relate_citations',dict(claim_id=claim,child=second,parent=first,relation='MIRROR',note='Mirror reproduces primary quote'))
        reopened=self.cli('source_lineage',dict(claim_id=claim));self.assertEqual(reopened['citations'],2);self.assertEqual(reopened['known_origin_groups'],1)
        self.assertEqual(len(reopened['links']),2);self.assertFalse(reopened['verified'])

    def ui(self):
        engine=QQmlEngine();window=QQuickWindow();window.resize(1200,820);window.show();bridge=previous.Bridge();component=QQmlComponent(engine);warnings=[]
        engine.warnings.connect(lambda rows:warnings.extend(r.toString() for r in rows))
        component.loadUrl(QUrl.fromLocalFile(str(PROJECT/'qml/components/ResearchWorkbenchSurface.qml')))
        self.wait(lambda:component.status()!=QQmlComponent.Loading);self.assertEqual(component.status(),QQmlComponent.Ready,[e.toString() for e in component.errors()])
        pane=component.createWithInitialProperties(dict(surfaceHost=bridge,width=1200,height=820));self.assertIsNotNone(pane)
        pane.setParent(window);pane.setParentItem(window.contentItem());self.objects.extend([pane,component,window,engine,bridge])
        self.wait(lambda:not pane.property('busy'));pane.setProperty('taskFilter','origin-task');pane.refresh();self.wait(lambda:not pane.property('busy'))
        return pane,window,bridge,warnings

    def open(self,pane,source,offset=0,length=16000):
        pane.setProperty('section','Original')
        self.assertTrue(pane.request('observation',dict(session=source['session'],observation_id=source['observation_id'],expected_version=source['version'],offset=offset,length=length)))
        self.wait(lambda:not pane.property('busy'))

    def click(self,window,name):
        item=find(window.contentItem(),name);self.assertIsNotNone(item);self.assertTrue(item.isVisible());self.assertTrue(item.isEnabled())
        point=item.mapToScene(QPointF(item.width()/2,item.height()/2));QTest.mouseClick(window,Qt.LeftButton,Qt.NoModifier,point.toPoint())

    def test_actual_qt_second_unicode_occurrence_paging_and_frozen_save(self):
        claim=self.claim();body='🙂 First same quote. Second same quote.\n'+'z'*17000
        source=wb.observe('select-session','selection.txt',body);pane,window,bridge,warnings=self.ui();self.open(pane,source)
        editor=find(window.contentItem(),'workbenchOriginal');position=body.rfind('same quote',0,100)
        start=len(body[:position].encode('utf-16-le'))//2;editor.select(start,start+len('same quote'))
        self.assertTrue(pane.quoteSelection());self.wait(lambda:not pane.property('busy'))
        binding=variant(pane.property('quoteBinding'));self.assertEqual(binding['offset'],position);self.assertEqual(binding['quote'],'same quote')
        self.assertTrue(pane.openFragment(16000));self.wait(lambda:not pane.property('busy'));self.assertEqual(variant(pane.property('quoteBinding')),binding)
        self.assertTrue(pane.openFragment(0));self.wait(lambda:not pane.property('busy'));self.wait(lambda:editor.property('selectedText')=='same quote')
        self.assertEqual(editor.property('selectionStart'),start)
        pane.setProperty('section','Påståenden');self.click(window,'claimCite');self.wait(lambda:not pane.property('busy'))
        citations=wb.claims('origin-task')['claims'][0]['citations'];self.assertEqual(len(citations),1);self.assertEqual(citations[0]['offset'],position)
        saved=[v['payload']['arguments'] for v in bridge.calls if v['payload'].get('operation')=='cite_claim'][-1]
        self.assertEqual(saved['expected_version'],source['version']);self.assertEqual(saved['session'],source['session']);self.assertTrue(saved['context_before'])
        self.assertFalse(warnings,warnings)

    def test_actual_qt_source_session_revision_switch_and_late_result_clear_selection(self):
        self.claim();one=wb.observe('session-one','one.txt','same quote; first source');two=wb.observe('session-two','two.txt','same quote; another source')
        pane,window,bridge,warnings=self.ui();self.open(pane,one)
        editor=find(window.contentItem(),'workbenchOriginal');editor.select(0,len('same quote'));self.assertTrue(pane.quoteSelection());self.wait(lambda:not pane.property('busy'))
        self.open(pane,two);self.assertEqual(pane.property('quoteDraft'),'');self.assertFalse(pane.canCiteQuote())
        editor.select(0,len('same quote'));self.assertTrue(pane.quoteSelection());self.wait(lambda:not pane.property('busy'))
        old=variant(pane.property('quoteBinding'));pane.setProperty('opened',dict(variant(pane.property('opened')),version='changed'))
        self.assertFalse(variant(pane.property('quoteBinding')));self.assertEqual(pane.property('quoteDraft'),'')
        self.open(pane,one);bridge.hold=True
        self.assertTrue(pane.request('observation',dict(session=two['session'],observation_id=two['observation_id'],expected_version=two['version'],offset=0)))
        pane.setProperty('taskFilter','different-task');bridge.hold=False;self.wait(lambda:not pane.property('busy'))
        self.assertFalse(variant(pane.property('opened')));self.assertFalse(pane.canCiteQuote());self.assertFalse(warnings,warnings)

    def test_actual_qt_catalog_counts_links_and_unknown_origin_visible(self):
        claim=self.claim();_,first=self.cited(claim,'primary.txt');_,second=self.cited(claim,'mirror.txt');self.cited(claim,'unknown.txt')
        self.link(claim,first,'PRIMARY');self.link(claim,second,'MIRROR',first)
        pane,window,bridge,warnings=self.ui();pane.setProperty('section','Påståenden')
        row=variant(pane.property('deskData'))['claims'][0];self.assertTrue(pane.reviewEvidence(row));self.wait(lambda:not pane.property('busy'))
        self.wait(lambda:find(window.contentItem(),'evidenceOriginCounts') is not None)
        label=find(window.contentItem(),'evidenceOriginCounts');self.assertTrue(label.isVisible());text=label.property('text')
        self.assertIn('3 citat',text);self.assertIn('1 uttryckliga ursprungsgrupper',text);self.assertIn('1 okända ursprung',text)
        pane_item=pane.findChild(previous.QObject,'researchClaimsPane');self.assertIsNotNone(pane_item)
        self.assertIn('MIRROR',pane_item.originText(second));self.assertFalse(warnings,warnings)


def load_tests(loader,tests,pattern):
    return unittest.TestSuite(OriginsSelectionTests(name) for name in sorted(OriginsSelectionTests.__dict__) if name.startswith('test_'))
