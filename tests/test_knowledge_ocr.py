"""Real installed Windows OCR, immutable derived search, source-region and Qt worker proofs."""
from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor
import gc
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
from PySide6.QtCore import QTimer,QUrl,Slot,QPoint,Qt
from PySide6.QtGui import QFont,QFontDatabase,QImage,QPainter,QPageSize,QPdfWriter
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from PIL import Image,ImageDraw,ImageFont
from backend import knowledge_atlas as atlas
from backend.knowledge_host import KnowledgeHost
from backend.platform_process import run_bounded
from backend.test_artifact_budget import ArtifactBudget
from tests.test_knowledge_reader import Host,variant,item
MEASUREMENTS=[]


def picture(path,text='Rotorflikar ger stabil funktion',x=40):
    image=Image.new('RGB',(960,180),'white')
    if text:ImageDraw.Draw(image).text((x,60),text,font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',42),fill='black')
    image.save(path)


def scanned_pdf(path,raster):
    from PySide6.QtCore import QRectF,Qt
    font_id=QFontDatabase.addApplicationFont('C:/Windows/Fonts/arial.ttf')
    families=QFontDatabase.applicationFontFamilies(font_id)
    if not families:raise RuntimeError('Installed Arial TTF unavailable')
    writer=QPdfWriter(str(path));writer.setResolution(72);writer.setPageSize(QPageSize(QPageSize.A4))
    painter=QPainter(writer)
    painter.drawImage(QRectF(40,120,520,97.5),QImage(str(raster)))
    writer.newPage();painter.setFont(QFont(families[0],14));painter.drawText(QRectF(40,40,470,100),Qt.TextWordWrap,'Ordinary native original text must remain unchanged.')
    painter.end();del painter,writer;gc.collect()


class OcrHost(Host):
    @Slot(str,result=bool)
    def knowledgeOcr(self,request):return self.bridge.ocr(request)
    @Slot(result=bool)
    def knowledgeOcrCancel(self):return self.bridge.cancel_ocr()
    @Slot(str,result=str)
    def knowledgeDerivation(self,request):return self.bridge.derivation_command(request)
    @Slot(str,result=bool)
    def knowledgeCompare(self,request):return self.bridge.compare(request)


class OcrTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        self.outer=TemporaryDirectory(prefix='gg-ocr-proof-');self.budget=ArtifactBudget(Path(self.outer.name));self.budget.__enter__()
        self.path=self.budget.path;self.store=self.path/'atlas';self.views=[];self.hosts=[]
    def tearDown(self):
        try:
            import shiboken6
            for view in self.views:view.close();view.setSource(QUrl());shiboken6.delete(view)
            for host in self.hosts:host.bridge.shutdown()
            self.app.processEvents();QTest.qWait(80);gc.collect();self.budget.check_budget()
        finally:
            try:self.budget.__exit__(*sys.exc_info())
            finally:self.outer.cleanup()
    def imported(self,path):
        value=atlas.import_paths([str(path)],root=self.store);self.assertEqual(value['status'],'IMPORTED',value)
        source=value['results'][0]['source_id'];return source,atlas.source_page(source,root=self.store)['revision']
    def wait(self,predicate,seconds=12):
        stop=time.monotonic()+seconds
        while time.monotonic()<stop:
            self.app.processEvents()
            if predicate():return
            QTest.qWait(10)
        self.fail('Owned OCR fixture exceeded its bounded wait')
    def cli(self,*args):
        code,out,err,trigger=run_bounded([sys.executable,'-X','utf8','-B',str(PROJECT/'gg-knowledge'),'--root',str(self.store),*map(str,args)],
            cwd=PROJECT,timeout=12,max_output_bytes=65536)
        self.assertEqual((code,trigger),(0,'NONE'),err.decode('utf-8','replace'));return json.loads(out)
    def capture(self):
        path=self.path/'capture.png';picture(path);source,revision=self.imported(path);return path,source,revision

    def test_screenshot_real_ocr_is_separate_search_and_cli_layer(self):
        path,source,revision=self.capture();original=atlas.source_page(source,root=self.store)
        self.assertFalse(atlas.snapshot('Rotorflikar',root=self.store)['hits'])
        result=atlas.recognize_ocr(source,1,root=self.store,revision=revision,language='sv-SE')
        self.assertEqual(result['status'],'OCR_READY',result);record=result['ocr']
        self.assertEqual(record['engine'],'Windows.Media.Ocr');self.assertEqual(record['language'],'sv-SE')
        self.assertEqual((record['width'],record['height']),(960,180));self.assertGreater(record['max_image_dimension'],0)
        self.assertIn('Rotorflikar',record['text']);self.assertTrue(record['words'])
        hit=atlas.snapshot('Rotorflikar',root=self.store)['hits'][0]
        self.assertEqual(hit['text_layer'],'OCR');self.assertEqual(hit['revision'],revision)
        page=atlas.ocr_page(source,1,root=self.store,revision=revision,selection=hit['selection'])
        self.assertEqual(page['status'],'PAGE_READY',page);self.assertEqual(page['selection']['rects'],[record['words'][0]['rect']])
        self.assertEqual(atlas.source_page(source,root=self.store)['text'],original['text'])
        self.assertEqual(page['identity'],original['identity']);self.assertEqual(page['original_text'],original['text'])
        exact=self.cli('page',source,1,'--revision',revision,'--ocr','--ocr-revision',record['ocr_revision'],'--start',hit['selection']['start'],'--end',hit['selection']['end'],'--quote','Rotorflikar')
        self.assertEqual(exact['selection']['quote'],'Rotorflikar');self.assertEqual(exact['text_layer'],'OCR')
        self.assertEqual(exact['source_position']['text_layer'],'OCR');self.assertEqual(exact['source_position']['end'],len(exact['text']))
        self.assertEqual(exact['original_source_position']['text_layer'],'ORIGINAL');self.assertEqual(exact['original_source_position']['end'],len(original['text']))
        self.assertNotIn('engine_version',record)
        MEASUREMENTS.append({'engine':record['engine'],'actual_language':record['language'],'OS_build':record['os_build'],'engine_version':'NOT_EXPOSED_BY_API','raster':[960,180],'words':len(record['words'])})

    def test_scanned_pdf_real_qml_word_region_worker_responsive_and_native_preserved(self):
        image=self.path/'input.png';picture(image);pdf=self.path/'scan.pdf';scanned_pdf(pdf,image)
        source,revision=self.imported(pdf);native=atlas.source_page(source,2,root=self.store,revision=revision)
        self.assertEqual(atlas.source_page(source,1,root=self.store)['text'],'')
        host=OcrHost(self.store);self.hosts.append(host);view=QQuickView();warnings=[]
        view.engine().warnings.connect(lambda errors:warnings.extend(error.toString() for error in errors))
        view.setResizeMode(QQuickView.SizeRootObjectToView);view.setSource(QUrl.fromLocalFile(str(PROJECT/'qml/components/KnowledgeSurface.qml')))
        self.assertEqual(view.status(),QQuickView.Ready,[e.toString() for e in view.errors()]);root=view.rootObject();root.setProperty('surfaceHost',host)
        view.resize(1280,800);view.show();self.views.append(view);root.openPageRevision(source,1,revision)
        self.wait(lambda:not root.property('pageBusy'));ticks=[];timer=QTimer();timer.setInterval(20);timer.timeout.connect(lambda:ticks.append(time.monotonic()));timer.start()
        root.setProperty('ocrLanguage','sv-SE');root.runOcr();self.assertTrue(root.property('ocrBusy'))
        self.wait(lambda:not root.property('ocrBusy'));timer.stop();self.assertGreater(len(ticks),3)
        self.wait(lambda:not root.property('pageBusy'));page=variant(root.property('pageView'))
        self.assertEqual(page['text_layer'],'OCR',page);self.assertEqual(page['page'],1);self.assertEqual(page['revision'],revision)
        self.assertIn('Originalet saknar textlager',item(root,'knowledgeReadProgress').property('text'))
        self.assertNotIn('text har inte tolkats',item(root,'knowledgeReadProgress').property('text'))
        hit=atlas.snapshot('Rotorflikar',root=self.store)['hits'][0];root.selectSearchHit(hit);self.wait(lambda:not root.property('pageBusy'))
        page=variant(root.property('pageView'));self.assertEqual(page['selection']['quote'],'Rotorflikar')
        region=item(root,'knowledgeSourceRegion');self.assertIsNotNone(region);raster=item(root,'knowledgeRasterImage')
        self.assertAlmostEqual(region.x()/raster.width(),page['selection']['rects'][0][0],places=5)
        self.assertEqual(atlas.source_page(source,2,root=self.store)['text'],native['text'])
        reject=atlas.recognize_ocr(source,2,root=self.store,revision=revision,language='sv-SE')
        self.assertEqual(reject['reason'],'OCR_NATIVE_TEXT_PRESERVED');self.assertEqual(warnings,[])
        MEASUREMENTS.append({'scope':'real OCR while Qt event loop runs','heartbeat_ticks':len(ticks)})

    def test_blank_missing_language_and_engine_error_are_distinct(self):
        blank=self.path/'blank.png';picture(blank,'');source,revision=self.imported(blank)
        result=atlas.recognize_ocr(source,1,root=self.store,revision=revision,language='sv-SE')
        self.assertEqual(result['status'],'BLANK',result);self.assertEqual(result['ocr']['words'],[])
        self.assertEqual(result['ocr']['blank_basis'],'UNIFORM_WHITE_RASTER')
        solid=self.path/'nonwhite.png';Image.new('RGB',(960,180),(32,64,96)).save(solid);solid_source,solid_revision=self.imported(solid)
        empty=atlas.recognize_ocr(solid_source,1,root=self.store,revision=solid_revision,language='sv-SE')
        self.assertEqual(empty['status'],'NO_TEXT',empty);self.assertEqual(empty['ocr']['language'],'sv-SE')
        missing=atlas.recognize_ocr(source,1,root=self.store,revision=revision,language='zz-ZZ')
        self.assertEqual(missing['status'],'LANGUAGE_MISSING',missing);self.assertIn('sv-SE',missing['available_languages'])
        with patch.object(atlas,'_ocr_worker',return_value={'status':'ERROR','reason':'OCR_ENGINE_ERROR'}):
            failure=atlas.recognize_ocr(source,1,root=self.store,revision=revision,language='sv-SE')
        self.assertEqual(failure['reason'],'OCR_ENGINE_ERROR')
        self.assertFalse(atlas.snapshot('Rotorflikar',root=self.store)['hits'])

    def test_captured_old_ocr_survives_and_late_result_after_reimport_is_rejected(self):
        path,source,revision=self.capture();first=atlas.recognize_ocr(source,1,root=self.store,revision=revision,language='sv-SE')
        self.assertEqual(first['status'],'OCR_READY',first);hit=atlas.snapshot('Rotorflikar',root=self.store)['hits'][0]
        picture(path,'Ventilflikar kräver ny granskning',80);source,new_revision=self.imported(path)
        self.assertNotEqual(new_revision,revision);self.assertFalse(atlas.snapshot('Rotorflikar',root=self.store)['hits'])
        old=atlas.ocr_page(source,1,root=self.store,revision=revision,selection=hit['selection'])
        self.assertEqual(old['status'],'PAGE_READY',old);self.assertTrue(old['historical']);self.assertEqual(old['ocr']['ocr_revision'],first['ocr']['ocr_revision'])
        ready=threading.Event();release=threading.Event();actual=atlas._ocr_worker
        def delayed(*args):
            result=actual(*args);ready.set()
            if not release.wait(12):raise RuntimeError('Owned OCR release missing')
            return result
        with ThreadPoolExecutor(max_workers=1) as pool,patch.object(atlas,'_ocr_worker',side_effect=delayed):
            future=pool.submit(atlas.recognize_ocr,source,1,root=self.store,revision=new_revision,language='sv-SE')
            try:
                self.wait(ready.is_set);picture(path,'Slutversion med annan region',120);self.imported(path)
            finally:release.set()
            late=future.result(timeout=12)
        self.assertEqual(late['reason'],'OCR_SOURCE_CHANGED');self.assertFalse(atlas.snapshot('Ventilflikar',root=self.store)['hits'])

    def test_actual_worker_cancellation_and_raster_limit_preserve_original(self):
        path,source,revision=self.capture();cancel=threading.Event();timer=threading.Timer(0.12,cancel.set);started=time.monotonic();timer.start()
        try:result=atlas.recognize_ocr(source,1,root=self.store,revision=revision,language='sv-SE',cancelled=cancel.is_set)
        finally:timer.join()
        self.assertEqual(result['reason'],'OCR_CANCELLED',result);self.assertLess(time.monotonic()-started,10)
        self.assertFalse(atlas.snapshot('Rotorflikar',root=self.store)['hits'])
        large=self.path/'large.png';Image.new('RGB',(3000,3000),'white').save(large);large_source,large_revision=self.imported(large)
        limited=atlas.recognize_ocr(large_source,1,root=self.store,revision=large_revision,language='sv-SE')
        self.assertEqual(limited['reason'],'OCR_RASTER_LIMIT',limited)
        self.assertTrue(atlas.source_page(source,root=self.store)['needs_ocr'])

    def test_ocr_hit_cannot_be_promoted_to_original_comparison_or_note_citation(self):
        path=self.path/'Rotorflikar.png';picture(path);source,revision=self.imported(path)
        result=atlas.recognize_ocr(source,1,root=self.store,revision=revision,language='sv-SE');self.assertEqual(result['status'],'OCR_READY',result)
        raw={'source_id':source,'revision':revision,'page':1,'quote':'Rotorflikar','text_layer':'OCR','ocr_revision':result['ocr']['ocr_revision']}
        self.assertEqual(atlas.source_page(source,root=self.store)['text'],'Rotorflikar')
        self.assertEqual(atlas.add_relation({'claim':'Derived OCR','relation_type':'SUPPORTS','citations':[raw]},root=self.store)['reason'],'OCR_DERIVED_CITATION_UNSUPPORTED')
        self.assertEqual(atlas.add_derivation({'kind':'RAW_NOTE','text':'Own note','actor':{'id':'human:test','kind':'HUMAN','label':'Test'},'citations':[raw],'inputs':[]},root=self.store)['reason'],'OCR_DERIVED_CITATION_UNSUPPORTED')
        self.assertEqual(atlas.compare_revisions(raw,root=self.store)['reason'],'OCR_DERIVED_CITATION_UNSUPPORTED')
        from backend.knowledge_scenes import _citation
        with self.assertRaisesRegex(ValueError,'OCR_DERIVED_CITATION_UNSUPPORTED'):_citation(raw,root=self.store,allow_historical=True)
        host=OcrHost(self.store);self.hosts.append(host);view=QQuickView();warnings=[]
        view.engine().warnings.connect(lambda errors:warnings.extend(error.toString() for error in errors))
        view.setSource(QUrl.fromLocalFile(str(PROJECT/'qml/components/KnowledgeSurface.qml')));self.assertEqual(view.status(),QQuickView.Ready)
        root=view.rootObject();root.setProperty('surfaceHost',host);view.resize(1280,800);view.show();self.views.append(view)
        hits=atlas.snapshot('Rotorflikar',root=self.store)['hits'];hit=next(hit for hit in hits if hit.get('text_layer')=='OCR')
        root.selectSearchHit(hit);self.wait(lambda:not root.property('pageBusy'));page=variant(root.property('pageView'))
        self.assertFalse(root.compareCitation(page));self.assertIn('OCR',root.property('notice'))
        self.assertTrue(root.openDerivations());self.assertIsNone(variant(root.property('derivationSource')))
        self.assertIn('OCR',root.property('derivationNotice'));self.assertFalse(root.findChild(object,'knowledgeDerivationQuote').property('enabled'))
        root.findChild(object,'knowledgeDerivationBody').setProperty('text','Own unbound raw observation')
        self.assertTrue(root.saveDerivation());self.assertEqual(variant(root.property('derivationSelected'))['citations'],[])
        self.assertEqual(warnings,[])


    def test_worker_fault_returns_wrong_dimensions_or_outside_rectangles_are_rejected(self):
        from backend import knowledge_ocr
        path=self.path/'fault.png';picture(path)
        valid={'status':'OCR_READY','width':960,'height':180,'language':'sv-SE','words':[{'text':'Fault','x':40,'y':60,'width':50,'height':20}]}
        cases=[({**valid,'width':961},'OCR_RASTER_MISMATCH'),
               ({**valid,'words':[{'text':'Fault','x':960.5,'y':60,'width':0.1,'height':20}]},'OCR_REGION_INVALID'),
               ({**valid,'words':[{'text':'Fault','x':959.5,'y':60,'width':1,'height':20}]},'OCR_REGION_INVALID')]
        for fake,reason in cases:
            # Fault-return injection tests validation only, not OCR accuracy.
            with patch('backend.platform_process.run_bounded',return_value=(0,json.dumps(fake).encode('utf-8'),b'','NONE')):
                rejected=knowledge_ocr.recognize(path,'sv-SE')
            self.assertEqual(rejected,{'status':'ERROR','reason':reason})

    def test_native_unicode61_fold_phrase_and_control_text_have_exact_spans(self):
        path=self.path/'unicode.txt'
        original='\x01\x02\x03 <marker>&amp;</marker> 🧭 Cafe\u0301, Räkor, motor\u2011safe.'
        path.write_text(original,encoding='utf-8');source,revision=self.imported(path)
        for query,expected in [('cafe','Cafe\u0301'),('Rakor','Räkor'),('amp','amp'),('motor-safe',None)]:
            hits=atlas.snapshot(query,root=self.store)['hits'];self.assertEqual(len(hits),1,(query,hits))
            selection=hits[0]['selection'];self.assertIsNotNone(selection,query)
            quote=original[selection['start']:selection['end']];self.assertEqual(quote,selection['quote'])
            if expected is not None:self.assertEqual(quote,expected)
            else:self.assertIn(quote,('motor','safe','motor\u2011safe'))
            cli=self.cli('page',source,1,'--revision',revision,'--start',selection['start'],'--end',selection['end'],'--quote',quote)
            self.assertEqual(cli['selection']['quote'],quote);self.assertEqual(cli['text'],original)
        # A separate writer may replace this source between hit collection and
        # its auxiliary highlight query. Both must still read the same snapshot.
        actual=atlas._reader_span;changed=[]
        def replace_between_queries(text,terms,**kwargs):
            if not changed:
                changed.append(True);path.write_text('Replacement without earlier terms.',encoding='utf-8');self.cli('import',path)
            return actual(text,terms,**kwargs)
        with patch.object(atlas,'_reader_span',side_effect=replace_between_queries):captured=atlas.snapshot('Rakor',root=self.store)['hits'][0]
        self.assertEqual(captured['revision'],revision);self.assertEqual(captured['selection']['quote'],'Räkor')
        self.assertFalse(atlas.snapshot('Rakor',root=self.store)['hits'])

    def test_real_ocr_accent_query_opens_actual_word_region_and_keeps_layer_when_unlocated(self):
        path=self.path/'accent.png';picture(path,'Räkor ger stabil funktion');source,revision=self.imported(path)
        result=atlas.recognize_ocr(source,1,root=self.store,revision=revision,language='sv-SE');self.assertEqual(result['status'],'OCR_READY',result)
        self.assertIn('Räkor',result['ocr']['text'])
        hit=atlas.snapshot('Rakor',root=self.store)['hits'][0]
        self.assertEqual(hit['selection']['quote'],'Räkor');self.assertEqual(hit['selection']['text_layer'],'OCR')
        host=OcrHost(self.store);self.hosts.append(host);view=QQuickView();warnings=[]
        view.engine().warnings.connect(lambda errors:warnings.extend(error.toString() for error in errors))
        view.setResizeMode(QQuickView.SizeRootObjectToView);view.setSource(QUrl.fromLocalFile(str(PROJECT/'qml/components/KnowledgeSurface.qml')))
        self.assertEqual(view.status(),QQuickView.Ready);root=view.rootObject();root.setProperty('surfaceHost',host);view.resize(1280,800);view.show();self.views.append(view)
        root.setProperty('searchQuery','Rakor');root.refresh()
        def find_row(parent):
            data=variant(parent.property('modelData'))
            if isinstance(data,dict) and data.get('source_id')==source and data.get('text_layer')=='OCR':return parent
            for child in parent.childItems():
                found=find_row(child)
                if found is not None:return found
            return None
        self.wait(lambda:find_row(root) is not None);row=find_row(root);point=row.mapToScene(row.boundingRect().center())
        QTest.mouseClick(view,Qt.LeftButton,Qt.NoModifier,QPoint(round(point.x()),round(point.y())))
        self.wait(lambda:not root.property('pageBusy') and variant(root.property('pageView')) is not None)
        page=variant(root.property('pageView'));self.assertEqual(page['text_layer'],'OCR');self.assertEqual(page['selection']['quote'],'Räkor')
        self.assertIsNotNone(item(root,'knowledgeSourceRegion'))
        cli=self.cli('page',source,1,'--revision',revision,'--ocr','--ocr-revision',hit['ocr_revision'],'--start',hit['selection']['start'],'--end',hit['selection']['end'],'--quote','Räkor')
        self.assertEqual(cli['selection']['quote'],page['selection']['quote'])
        with patch.object(atlas,'_reader_span',return_value=None):unlocated=atlas.snapshot('Rakor',root=self.store)['hits'][0]
        self.assertEqual(unlocated['selection']['text_layer'],'OCR');self.assertEqual(unlocated['selection']['ocr_revision'],hit['ocr_revision'])
        root.selectSearchHit(unlocated);self.wait(lambda:not root.property('pageBusy'))
        full=variant(root.property('pageView'));self.assertEqual(full['text_layer'],'OCR');self.assertEqual(full['selection']['location_status'],'UNLOCATED')
        self.assertEqual(full['ocr']['ocr_revision'],hit['ocr_revision']);self.assertIn('ordregion',root.property('notice'))
        legacy={**hit,'selection':None};legacy.pop('ocr_revision')
        root.selectSearchHit(legacy)
        self.assertIn('saknar sparad OCR-revision',root.property('notice'));self.assertFalse(root.property('pageBusy'))
        self.assertEqual(variant(root.property('pageView'))['text_layer'],'OCR')
        self.assertEqual(warnings,[])

    def test_cancel_before_final_writer_admission_publishes_no_derived_rows(self):
        path,source,revision=self.capture();ready=threading.Event();release=threading.Event();cancel=threading.Event()
        actual=atlas.json.dumps
        def gated(value,*args,**kwargs):
            if isinstance(value,dict) and value.get('source_id')==source and value.get('coordinate_space')=='raster-normalized-top-left' and 'ocr_revision' not in value:
                ready.set()
                if not release.wait(10):raise RuntimeError('Owned final-writer barrier timed out')
            return actual(value,*args,**kwargs)
        with ThreadPoolExecutor(max_workers=1) as pool,patch.object(atlas.json,'dumps',side_effect=gated):
            future=pool.submit(atlas.recognize_ocr,source,1,root=self.store,revision=revision,language='sv-SE',cancelled=cancel.is_set)
            try:
                self.wait(ready.is_set)
                with atlas._LOCK:
                    cancel.set();release.set();QTest.qWait(30)
            finally:release.set()
            result=future.result(timeout=12)
        self.assertEqual(result['reason'],'OCR_CANCELLED',result)
        with atlas._db(self.store) as db:
            for table in ('ocr_pages','ocr_heads','ocr_fts'):
                self.assertEqual(db.execute('SELECT count(*) FROM '+table+' WHERE source_id=?',(source,)).fetchone()[0],0,table)

    def test_real_tilted_textangle_overlay_marks_original_ink_without_rotating_source(self):
        small=Image.new('RGB',(480,120),'white')
        ImageDraw.Draw(small).text((20,25),'Rotorflikar',font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',65),fill='black')
        tilted=small.rotate(15,expand=True,fillcolor='white');canvas=Image.new('RGB',(tilted.width+160,tilted.height+160),'white');canvas.paste(tilted,(80,80))
        path=self.path/'tilted.png';canvas.save(path);original=path.read_bytes();source,revision=self.imported(path)
        result=atlas.recognize_ocr(source,1,root=self.store,revision=revision,language='sv-SE');self.assertEqual(result['status'],'OCR_READY',result)
        record=result['ocr'];self.assertGreater(abs(record['angle']),5);self.assertIn('Rotorflikar',record['text'])
        word=next(word for word in record['words'] if word['text']=='Rotorflikar');raw=word['engine_rect'];rect=word['rect'];width,height=canvas.size
        points=[(index%width,index//width) for index,value in enumerate(canvas.convert('L').getdata()) if value<100]
        self.assertGreater(len(points),1000)
        raw_count=sum(raw[0]<=x+0.5<=raw[0]+raw[2] and raw[1]<=y+0.5<=raw[1]+raw[3] for x,y in points)
        corrected_count=sum(rect[0]*width<=x+0.5<=(rect[0]+rect[2])*width and rect[1]*height<=y+0.5<=(rect[1]+rect[3])*height for x,y in points)
        self.assertLess(raw_count/len(points),0.9,'Fixture no longer demonstrates the raw-box angle mismatch')
        self.assertGreaterEqual(corrected_count/len(points),0.95);self.assertLess(rect[2]*rect[3],0.25)
        self.assertTrue(all(0<=x<=1 and 0<=y<=1 for x,y in word['polygon']))
        self.assertEqual(path.read_bytes(),original)
        hit=atlas.snapshot('Rotorflikar',root=self.store)['hits'][0]
        opened=atlas.ocr_page(source,1,root=self.store,revision=revision,selection=hit['selection'])
        self.assertEqual(opened['selection']['rects'],[rect]);self.assertEqual(opened['selection']['polygons'],[word['polygon']])
        self.assertEqual(opened['visual_digest'],record['raster_digest']);self.assertEqual(opened['ocr']['overlay_rotation']['clockwise_degrees'],record['angle'])
        MEASUREMENTS.append({'scope':'real tilted PNG word geometry','angle':record['angle'],'raster':list(canvas.size),
                             'dark_pixels':len(points),'raw_box_coverage':raw_count/len(points),'original_overlay_coverage':corrected_count/len(points)})


if __name__=='__main__':unittest.main()
