"""Actual QtPdf/WinRT/CLI/UI checks for explicit document fields; owned scratch."""
from __future__ import annotations
from copy import deepcopy
import gc
import hashlib
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import threading
import time
import unittest
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
os.environ.setdefault('QT_QUICK_BACKEND','software')
os.environ.setdefault('QT_QUICK_CONTROLS_STYLE','Basic')
PROJECT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(PROJECT));sys.path.insert(0,str(PROJECT/'tests'))
from PySide6.QtCore import QUrl,Slot,Signal,QRectF,Qt
from PySide6.QtGui import QFont,QFontDatabase,QPainter,QPdfWriter,QPageSize
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from PIL import Image,ImageDraw,ImageFont
from backend import knowledge_atlas as atlas,knowledge_fields as fields
from backend.knowledge_host import KnowledgeHost
from backend.platform_process import run_bounded
from backend.test_artifact_budget import ArtifactBudget
from tests.test_knowledge_reader import Host,variant,item

ACTOR=dict(id='human:local',label='Owner fixture',kind='HUMAN')
TEXT='🧭 Own invoice\nSubtotal       120,00\nTotal          120,00\nCurrency       SEK\nIssued         2026-12-01\n'

def make_pdf(path):
    font_id=QFontDatabase.addApplicationFont('C:/Windows/Fonts/arial.ttf')
    families=QFontDatabase.applicationFontFamilies(font_id)
    if not families:raise RuntimeError('Installed Arial unavailable')
    writer=QPdfWriter(str(path));writer.setResolution(72);writer.setPageSize(QPageSize(QPageSize.A4))
    painter=QPainter(writer);painter.setFont(QFont(families[0],14));painter.setPen(Qt.GlobalColor.black)
    for label,value,y in [('Subtotal','120,00',80),('Total','120,00',140),('Currency','SEK',200),('Issued','2026-12-01',260)]:
        # Separate draw calls/columns: the source extraction may flatten newlines.
        painter.drawText(QRectF(40,y,140,30),Qt.AlignmentFlag.AlignLeft,label)
        painter.drawText(QRectF(270,y,180,30),Qt.AlignmentFlag.AlignLeft,value)
    painter.end();del painter,writer;gc.collect()

class FieldHost(Host):
    knowledgeFieldReady=Signal(str)
    def __init__(self,store):
        super().__init__(store);self.bridge.fieldReady.connect(self.knowledgeFieldReady.emit)
    @Slot(str,result=str)
    def knowledgeFields(self,raw):return self.bridge.field_read(raw)
    @Slot(str,result=bool)
    def knowledgeFieldAction(self,raw):return self.bridge.field_command(raw)
    @Slot(result=bool)
    def knowledgeFieldCancel(self):return self.bridge.field_cancel()

class FieldTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        self.outer=TemporaryDirectory(prefix='gg-fields-');self.budget=ArtifactBudget(Path(self.outer.name));self.budget.__enter__()
        self.path=self.budget.path;self.store=self.path/'atlas';self.views=[];self.hosts=[]
    def tearDown(self):
        try:
            import shiboken6
            for view in self.views:view.close();view.setSource(QUrl());shiboken6.delete(view)
            for host in self.hosts:host.bridge.shutdown()
            self.app.processEvents();QTest.qWait(30);gc.collect();self.budget.check_budget()
        finally:
            try:self.budget.__exit__(*sys.exc_info())
            finally:self.outer.cleanup()
    def imported(self,path):
        result=atlas.import_paths([str(path)],root=self.store);self.assertEqual(result['status'],'IMPORTED',result)
        source=result['results'][0]['source_id'];return atlas.source_page(source,root=self.store)
    def txt(self):
        path=self.path/'bill.txt';path.write_text(TEXT,encoding='utf-8');return path,self.imported(path)
    def proposal(self,page,label='Total',value='120,00',value_occurrence=1,kind='AMOUNT',locale='sv-SE',normalized='120.00',text=None,ocr_revision=''):
        text=page['text'] if text is None else text
        start=text.index(label);first=-1
        for _ in range(value_occurrence+1):first=text.index(value,first+1)
        return dict(source_id=page['source_id'],revision=page['revision'],page=page['page'],text_layer='OCR' if ocr_revision else 'ORIGINAL',ocr_revision=ocr_revision,
            label_span=dict(start=start,end=start+len(label),quote=label),value_span=dict(start=first,end=first+len(value),quote=value),row_label=label,kind=kind,locale=locale,normalized=normalized)
    def checked(self,p):
        result=fields.check(p,root=self.store);self.assertEqual(result['status'],'FIELD_CHECKED',result);return result
    def cli(self,*args,ok=True):
        code,out,err,trigger=run_bounded([sys.executable,'-X','utf8','-B',str(PROJECT/'gg-knowledge'),'--root',str(self.store),*map(str,args)],cwd=PROJECT,timeout=25,max_output_bytes=100000)
        self.assertEqual(trigger,'NONE',err.decode('utf-8','replace'));self.assertEqual(code,0 if ok else 1);return json.loads(out)
    def wait(self,predicate,seconds=25):
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:
            self.app.processEvents()
            if predicate():return
            QTest.qWait(10)
        self.fail('Owned field worker timed out')
    def test_txt_equal_numbers_independent_judgments_and_unicode(self):
        _,page=self.txt();right=self.proposal(page);wrong=self.proposal(page,value_occurrence=0)
        a=self.checked(right);b=self.checked(wrong)
        self.assertEqual(a['assessment']['source_binding']['status'],'SOURCE_BOUND')
        self.assertEqual(b['assessment']['source_binding']['status'],'SOURCE_BOUND')
        self.assertEqual(a['assessment']['row_association']['status'],'MATCH')
        self.assertEqual(b['assessment']['row_association']['status'],'MISMATCH')
        self.assertEqual(b['assessment']['normalization']['status'],'MATCH')
        c=self.checked(dict(right,normalized='130.00'))
        self.assertEqual(c['assessment']['row_association']['status'],'MATCH');self.assertEqual(c['assessment']['normalization']['status'],'MISMATCH')
        d=self.checked(self.proposal(page,'Subtotal',value_occurrence=0))
        self.assertNotEqual(d['proposal']['value_span'],a['proposal']['value_span'])
    def test_strict_decimal_currency_and_date_parsers(self):
        for raw,kind,locale,value in [('1 234,50','AMOUNT','sv-SE','1234.50'),('1,234.50','AMOUNT','en-US','1234.50'),('-0,50','AMOUNT','sv-SE','-0.50'),('2026-12-01','DATE','','2026-12-01'),('SEK','CURRENCY','','SEK'),('€','CURRENCY','','EUR')]:
            with self.subTest(raw=raw):self.assertEqual(fields.normalize(raw,kind,locale)['value'],value)
        for raw,kind,locale,status in [('1,234','AMOUNT','','AMBIGUOUS'),('120.00','AMOUNT','sv-SE','INVALID'),('1,23.00','AMOUNT','en-US','INVALID'),('NaN','AMOUNT','en-US','INVALID'),('$','CURRENCY','','AMBIGUOUS'),('kr','CURRENCY','','AMBIGUOUS'),('XXX','CURRENCY','','UNKNOWN'),('01/02/2026','DATE','','UNKNOWN'),('2026-02-29','DATE','','INVALID')]:
            with self.subTest(raw=raw):self.assertEqual(fields.normalize(raw,kind,locale)['status'],status)
        _,page=self.txt()
        for label,value,kind,normalized in [('Currency','SEK','CURRENCY','SEK'),('Issued','2026-12-01','DATE','2026-12-01')]:
            result=self.checked(self.proposal(page,label,value,0,kind,'',normalized));self.assertEqual(result['assessment']['row_association']['status'],'MATCH');self.assertEqual(result['assessment']['normalization']['status'],'MATCH')
    def test_malformed_source_spans_and_identity_fail_closed(self):
        _,page=self.txt();p=self.proposal(page)
        broken=[]
        for patcher in [lambda x:x.update(revision='missing'),lambda x:x.update(row_label='Balance'),lambda x:x['value_span'].update(start=True),lambda x:x['label_span'].update(end=999999),lambda x:x['value_span'].update(quote='130,00'),lambda x:x.update(source_digest='f'*64),lambda x:x.update(text_layer='OCR'),lambda x:x.update(label_span=x['value_span'])]:
            value=deepcopy(p);patcher(value);broken.append(value)
        for value in broken:self.assertEqual(fields.check(value,root=self.store)['status'],'ERROR',value)
    def test_real_pdf_spatial_row_check_ignores_flattened_text_association(self):
        path=self.path/'receipt.pdf';make_pdf(path);page=self.imported(path)
        good=self.checked(self.proposal(page));bad=self.checked(self.proposal(page,value_occurrence=0))
        self.assertEqual(good['assessment']['row_association']['basis'],'ACTUAL_QTPDF_SELECTION_GEOMETRY')
        self.assertEqual(good['assessment']['row_association']['status'],'MATCH',good)
        self.assertEqual(bad['assessment']['row_association']['status'],'MISMATCH',bad)
        self.assertEqual(bad['assessment']['normalization']['status'],'MATCH')
        mismatched=self.checked(dict(self.proposal(page),normalized='130.00'))
        self.assertEqual(mismatched['assessment']['normalization']['status'],'MISMATCH');self.assertEqual(mismatched['assessment']['row_association']['status'],'MATCH')
        saved=fields.save(dict(proposal=good['proposal'],actor=ACTOR),root=self.store);self.assertEqual(saved['status'],'FIELD_SAVED')
        reopened=fields.open_field(good['proposal'],root=self.store)
        self.assertEqual(reopened['status'],'PAGE_READY',reopened);self.assertEqual(reopened['selection']['quote'],'120,00');self.assertTrue(reopened['selection']['rects'])
        listed=fields.list_fields(root=self.store);self.assertEqual(listed['revisions'][0]['assessment']['row_association']['status'],'UNKNOWN')
    def test_saved_history_cli_reopen_and_stale_source(self):
        path,page=self.txt();p=self.proposal(page);manifest=self.path/'field.json';manifest.write_text(json.dumps(p),encoding='utf-8')
        self.assertEqual(self.cli('field-check',manifest)['status'],'FIELD_CHECKED')
        save_manifest=self.path/'save.json';save_manifest.write_text(json.dumps(dict(proposal=p,actor=ACTOR)),encoding='utf-8')
        first=self.cli('field-save',save_manifest);self.assertEqual(first['status'],'FIELD_SAVED')
        rows=self.cli('fields')['revisions'];self.assertEqual(len(rows),1);self.assertEqual(rows[0]['proposal']['value_span']['start'],p['value_span']['start'])
        next_payload=dict(proposal=dict(p,normalized='130.00'),actor=ACTOR,record_id=first['revision']['record_id'],previous_id=first['revision']['id'])
        second=fields.save(next_payload,root=self.store);self.assertEqual(second['status'],'FIELD_SAVED')
        self.assertEqual(fields.save(next_payload,root=self.store)['reason'],'FIELD_HEAD_CHANGED')
        revisions=fields.list_fields(root=self.store)['revisions'];self.assertEqual(len(revisions),2);self.assertEqual(sum(r['is_current'] for r in revisions),1)
        bundle=atlas.export_derivations(root=self.store);self.assertEqual(bundle['status'],'PROVENANCE_EXPORTED',bundle)
        self.assertEqual(atlas.import_derivations(bundle['bundle'],root=self.store)['status'],'PROVENANCE_IMPORTED')
        self.assertEqual(self.cli('field-open',manifest)['selection']['quote'],'120,00')
        path.write_text(TEXT+'New original context\n',encoding='utf-8');self.imported(path)
        stale=self.checked(p);self.assertEqual(stale['assessment']['source_binding']['state'],'STALE')
        self.assertEqual(fields.save(dict(proposal=p,actor=ACTOR),root=self.store)['reason'],'FIELD_SOURCE_CHANGED')
        exact=self.cli('field-open',manifest);self.assertEqual(exact['revision'],p['revision']);self.assertEqual(exact['selection']['start'],p['value_span']['start'])
    def test_cancel_and_source_or_history_head_change_under_writer_lock(self):
        path,page=self.txt();p=self.proposal(page);self.assertEqual(fields.save(dict(proposal=p,actor=ACTOR),root=self.store,cancelled=lambda:True)['reason'],'FIELD_CANCELLED')
        original=fields.check
        def changed(*args,**kwargs):
            result=original(*args,**kwargs);path.write_text(TEXT+'Changed during check\n',encoding='utf-8');self.imported(path);return result
        with patch.object(fields,'check',side_effect=changed):result=fields.save(dict(proposal=p,actor=ACTOR),root=self.store)
        self.assertEqual(result['reason'],'FIELD_SOURCE_CHANGED');self.assertEqual(fields.list_fields(root=self.store)['counts']['revisions'],0)
        _,page=self.txt();p=self.proposal(page);flag=threading.Event();store_limit=atlas._store_limit
        def cancel_on_admission(*args):store_limit(*args);flag.set()
        with patch.object(atlas,'_store_limit',side_effect=cancel_on_admission):result=fields.save(dict(proposal=p,actor=ACTOR),root=self.store,cancelled=flag.is_set)
        self.assertEqual(result['reason'],'FIELD_CANCELLED');self.assertEqual(fields.list_fields(root=self.store)['counts']['revisions'],0)
    def test_real_ocr_lines_words_stale_ocr_and_legacy_unknown(self):
        path=self.path/'Total 120,00.png';image=Image.new('RGB',(1100,360),'white');draw=ImageDraw.Draw(image);font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',42)
        draw.text((40,60),'Subtotal 120,00',font=font,fill='black');draw.text((40,180),'Total 120,00',font=font,fill='black');image.save(path)
        page=self.imported(path)
        self.assertEqual(fields.check(self.proposal(page,value_occurrence=0),root=self.store)['reason'],'FIELD_IMAGE_REQUIRES_OCR')
        result=atlas.recognize_ocr(page['source_id'],1,root=self.store,revision=page['revision'],language='sv-SE')
        self.assertEqual(result['status'],'OCR_READY',result);ocr=result['ocr'];self.assertEqual(ocr['line_identity_basis'],'WINRT_LINES_ENUMERATION')
        self.assertTrue(all('line_id' in w and 'word_id' in w for w in ocr['words']));self.assertIn('\n',ocr['text'])
        p=self.proposal(page,text=ocr['text'],ocr_revision=ocr['ocr_revision']);good=self.checked(p);bad=self.checked(dict(p,value_span=self.proposal(page,value_occurrence=0,text=ocr['text'],ocr_revision=ocr['ocr_revision'])['value_span']))
        self.assertEqual(good['assessment']['row_association']['status'],'MATCH',good);self.assertEqual(bad['assessment']['row_association']['status'],'MISMATCH',bad)
        self.assertEqual(bad['assessment']['normalization']['status'],'MATCH');self.assertTrue(good['assessment']['row_association']['value_region']['words'])
        saved=fields.save(dict(proposal=p,actor=ACTOR),root=self.store);self.assertEqual(saved['status'],'FIELD_SAVED')
        self.assertTrue(saved['revision']['proposal']['ocr_regions']['value']['words'])
        forged=deepcopy(good['proposal']);forged['ocr_regions']['value']['words'][0]['rect']=[0,0,1,1]
        self.assertEqual(fields.check(forged,root=self.store)['reason'],'FIELD_OCR_REGION_MISMATCH')
        reopened=fields.open_field(p,root=self.store);self.assertEqual(reopened['text_layer'],'OCR');self.assertEqual(reopened['selection']['ocr_revision'],ocr['ocr_revision']);self.assertTrue(reopened['selection']['polygons'])
        native=atlas.add_derivation(dict(kind='INTERPRETATION',text='Attempt native OCR citation',actor=ACTOR,citations=[dict(source_id=p['source_id'],revision=p['revision'],page=1,quote='120,00',text_layer='OCR',ocr_revision=p['ocr_revision'])]),root=self.store)
        self.assertEqual(native['reason'],'OCR_DERIVED_CITATION_UNSUPPORTED')
        legacy=deepcopy(ocr);legacy.pop('line_identity_basis');legacy['ocr_revision']='legacy-fixture'
        for word in legacy['words']:word.pop('line_id');word.pop('word_id')
        with atlas._LOCK,atlas._db(self.store) as db:
            db.execute('INSERT INTO ocr_pages VALUES(?,?,?,?,?,?,?)',(p['source_id'],p['revision'],1,legacy['ocr_revision'],json.dumps(legacy),len(legacy['text']),time.time()))
            db.execute('UPDATE ocr_heads SET ocr_revision=? WHERE source_id=? AND revision=? AND page=1',(legacy['ocr_revision'],p['source_id'],p['revision']))
        old=self.checked(p);self.assertEqual(old['assessment']['source_binding']['state'],'STALE')
        unknown=self.checked(dict(p,ocr_revision=legacy['ocr_revision']));self.assertEqual(unknown['assessment']['source_binding']['status'],'SOURCE_BOUND');self.assertEqual(unknown['assessment']['row_association']['status'],'UNKNOWN');self.assertEqual(unknown['assessment']['row_association']['action'],'RERUN_OCR_FOR_LINE_IDS')
        self.assertEqual(fields.save(dict(proposal=p,actor=ACTOR),root=self.store)['reason'],'FIELD_SOURCE_CHANGED')
    def test_real_qml_selection_field_save_check_reopen_and_worker(self):
        _,page=self.txt();host=FieldHost(self.store);self.hosts.append(host);view=QQuickView();warnings=[]
        view.engine().warnings.connect(lambda errors:warnings.extend(e.toString() for e in errors))
        view.setResizeMode(QQuickView.SizeRootObjectToView);view.setSource(QUrl.fromLocalFile(str(PROJECT/'qml/components/KnowledgeSurface.qml')))
        self.assertEqual(view.status(),QQuickView.Ready,[e.toString() for e in view.errors()]);root=view.rootObject();root.setProperty('surfaceHost',host)
        view.resize(1280,800);view.show();self.views.append(view);root.openPageRevision(page['source_id'],1,page['revision']);self.wait(lambda:not root.property('pageBusy'))
        root.setProperty('pageTextMode',True);self.app.processEvents()
        p=self.proposal(page);text_item=item(root,'knowledgeSourceText')
        if text_item is None:
            # The canonical reader currently exposes its text by id rather than objectName.
            from PySide6.QtQml import QQmlExpression,QQmlEngine
            context=QQmlEngine.contextForObject(root);expr=QQmlExpression(context,root,'sourceText');text_item=expr.evaluate()[0]
        self.assertIsNotNone(text_item)
        # Exercise the actual QML code-point capture path after a non-BMP marker.
        def display_offset(offset):return len(page['text'][:offset].replace('\r\n','\n').encode('utf-16-le'))//2
        start=p['label_span']['start'];end=p['label_span']['end'];text_item.select(display_offset(start),display_offset(end));self.assertTrue(root.fieldCapture('label'))
        start=p['value_span']['start'];end=p['value_span']['end'];text_item.select(display_offset(start),display_offset(end));self.assertTrue(root.fieldCapture('value'))
        self.assertTrue(root.openFields());self.app.processEvents();QTest.qWait(30)
        item(view.contentItem(),'knowledgeFieldKind').setProperty('currentIndex',1);item(view.contentItem(),'knowledgeFieldLocale').setProperty('currentIndex',1);item(view.contentItem(),'knowledgeFieldNormalized').setProperty('text','120.00')
        self.assertTrue(root.fieldSend('check'));self.wait(lambda:not root.property('fieldBusy'));assessment=variant(root.property('fieldAssessment'))
        self.assertIsNotNone(assessment,dict(notice=root.property('fieldNotice'),proposal=variant(root.fieldProposal()),warnings=warnings))
        self.assertEqual(assessment['row_association']['status'],'MATCH');self.assertEqual(assessment['normalization']['status'],'MATCH')
        self.assertTrue(root.fieldSend('save'));self.wait(lambda:not root.property('fieldBusy'));self.assertEqual(len(variant(root.property('fieldRows'))),1)
        self.assertTrue(root.openFieldPart('value'));self.wait(lambda:not root.property('pageBusy'));reopened=variant(root.property('pageView'));self.assertEqual(reopened['selection']['start'],p['value_span']['start'])
        self.assertFalse(any('ReferenceError' in w or 'TypeError' in w for w in warnings),warnings)

if __name__=='__main__':unittest.main(verbosity=2)
