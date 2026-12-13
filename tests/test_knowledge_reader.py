"""Bounded real PDF/Qt reader, archive selection and completed WEB receipt proofs."""
from __future__ import annotations
import json
import gc
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
import unittest
import zipfile

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
os.environ.setdefault('QT_QUICK_BACKEND','software')
os.environ.setdefault('QT_QUICK_CONTROLS_STYLE','Basic')
PROJECT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(PROJECT))
from PySide6.QtCore import QObject,QUrl,Signal,Slot
from PySide6.QtTest import QTest
from PySide6.QtQuick import QQuickView
from PySide6.QtWidgets import QApplication
from backend import knowledge_atlas as atlas
from backend.knowledge_host import KnowledgeHost
from backend.platform_process import run_bounded
from backend.test_artifact_budget import ArtifactBudget
from tests.test_knowledge_atlas import make_pdf
MEASUREMENTS=[]


def make_drawing(path):
    make_pdf(path,['Prime local font'])
    from PySide6.QtCore import QRectF,Qt
    from PySide6.QtGui import QFont,QFontDatabase,QPainter,QPageSize,QPdfWriter
    writer=QPdfWriter(str(path));writer.setResolution(72);writer.setPageSize(QPageSize(QPageSize.A4))
    painter=QPainter(writer);painter.setPen(Qt.black);painter.setFont(QFont(QFontDatabase.families()[0],14))
    painter.drawText(QRectF(40,40,470,80),Qt.TextWordWrap,'Drawing reference. Rotor clearance is exact.')
    painter.drawLine(80,140,400,140);painter.drawLine(180,100,180,360)
    layout=writer.pageLayout();left=layout.paintRectPoints().left();top=layout.paintRectPoints().top()
    painter.drawRect(80,180,320,180)
    writer.newPage();painter.drawText(QRectF(40,40,470,80),Qt.TextWordWrap,'Second source page.')
    painter.end();del painter,writer;gc.collect()
    return [(180+left)/595,(140+top)/842]


def variant(value):
    return value.toVariant() if hasattr(value,'toVariant') else value


def item(root,name):
    if root.objectName()==name:return root
    for child in root.childItems():
        found=item(child,name)
        if found is not None:return found
    return None


class Host(QObject):
    knowledgeUpdated=Signal(str)
    knowledgePageReady=Signal(str)
    knowledgeTextReady=Signal(str)
    knowledgeWebReceiptReady=Signal(str)
    knowledgeImportFinished=Signal(str)
    def __init__(self,store):
        super().__init__();self.bridge=KnowledgeHost(root=store)
        self.bridge.updated.connect(self.knowledgeUpdated.emit)
        self.bridge.pageReady.connect(self.knowledgePageReady.emit)
        self.bridge.pageTextReady.connect(self.knowledgeTextReady.emit)
        self.bridge.webReceiptReady.connect(self.knowledgeWebReceiptReady.emit)
        self.bridge.importFinished.connect(self.knowledgeImportFinished.emit)
    @Slot(str,str,result=str)
    def knowledgeSnapshot(self,query,kind):return self.bridge.snapshot(query,kind)
    @Slot(str,result=str)
    def knowledgeDetail(self,source):return self.bridge.detail(source)
    @Slot(str,int,result=bool)
    def knowledgePage(self,source,page):return self.bridge.page(source,page)
    @Slot(str,int,str,result=bool)
    def knowledgePageRevision(self,source,page,revision):return self.bridge.page(source,page,revision=revision)
    @Slot(str,result=bool)
    def knowledgeReaderPage(self,request):return self.bridge.reader_page(request)
    @Slot(str,result=str)
    def knowledgeReader(self,request):return self.bridge.reader(request)
    @Slot(str,result=bool)
    def knowledgeReaderAction(self,request):return self.bridge.reader_action(request)
    @Slot(str,result=bool)
    def knowledgeImport(self,paths):return self.bridge.import_paths(paths)


class WebReceiptHost(Host):
    def __init__(self,store,directory):super().__init__(store);self.directory=directory
    @Slot(result=str)
    def webProfilePath(self):return str(self.directory/'profile')
    @Slot(result=str)
    def webDownloadDirectory(self):return str(self.directory)
    @Slot(str,result=bool)
    def knowledgeWebDownload(self,receipt):return self.bridge.web_download(receipt,directory=self.directory)
    @Slot(str,result=str)
    def knowledgeWebDownloadReceipt(self,receipt):return self.bridge.register_web_download(receipt,directory=self.directory)


class ReaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        self.outer=TemporaryDirectory(prefix='gg-reader-proof-')
        self.budget=ArtifactBudget(Path(self.outer.name));self.budget.__enter__()
        self.path=self.budget.path;self.store=self.path/'atlas';self.views=[];self.hosts=[];self.engines=[]
    def tearDown(self):
        try:
            import shiboken6
            for view in self.views:
                view.close();view.setSource(QUrl());view.engine().clearComponentCache();shiboken6.delete(view)
            for engine in self.engines:
                for window in engine.rootObjects():window.close()
                shiboken6.delete(engine)
            for host in self.hosts:host.bridge.shutdown()
            self.app.processEvents();QTest.qWait(80);gc.collect();self.budget.check_budget()
        finally:
            try:self.budget.__exit__(*sys.exc_info())
            finally:self.outer.cleanup()
    def imported(self,path):
        result=atlas.import_paths([str(path)],root=self.store)
        self.assertEqual(result['status'],'IMPORTED',result)
        return result['results'][0]
    def cli(self,*args,ok=True):
        code,out,err,trigger=run_bounded([sys.executable,'-X','utf8','-B',str(PROJECT/'gg-knowledge'),'--root',str(self.store),*map(str,args)],
            cwd=PROJECT,timeout=12,max_output_bytes=65536)
        self.assertEqual(trigger,'NONE');self.assertEqual(code,0 if ok else 1,err.decode('utf-8','replace'))
        return json.loads(out)
    def receipt(self,host,receipt,directory):
        results=[]
        def capture(raw):results.append(json.loads(raw))
        host.bridge.webReceiptReady.connect(capture)
        try:
            pending=json.loads(host.bridge.register_web_download(json.dumps(receipt),directory=directory))
            if pending['status']=='WEB_PDF_RECEIPT_PENDING':
                self.wait(lambda:bool(results));return results[-1]
            return pending
        finally:host.bridge.webReceiptReady.disconnect(capture)
    def wait(self,predicate,timeout=9000):
        stop=time.monotonic()+timeout/1000
        while time.monotonic()<stop:
            self.app.processEvents()
            if predicate():return
            QTest.qWait(10)
        self.fail('Owned Qt worker/view did not reach expected bounded state')
    def view(self):
        host=Host(self.store);self.hosts.append(host)
        view=QQuickView();warnings=[]
        view.engine().warnings.connect(lambda values:warnings.extend(value.toString() for value in values))
        view.setResizeMode(QQuickView.SizeRootObjectToView)
        view.setSource(QUrl.fromLocalFile(str(PROJECT/'qml/components/KnowledgeSurface.qml')))
        self.assertEqual(view.status(),QQuickView.Ready,[e.toString() for e in view.errors()])
        view.rootObject().setProperty('surfaceHost',host);view.resize(1280,800);view.show()
        self.views.append(view);QTest.qWait(20)
        return view,view.rootObject(),host,warnings
    def page(self,root):
        self.wait(lambda:not root.property('pageBusy'))
        value=variant(root.property('pageView'));self.assertIsInstance(value,dict)
        self.assertIn(value['status'],('PAGE_READY','TEXT_READY'))
        return value

    def test_exact_pdf_identity_span_cli_and_old_revision(self):
        path=self.path/'manual.pdf';make_pdf(path,['Cover','Cold context. Rotor clearance is 0.04 mm.'])
        source=self.imported(path)['source_id'];hit=atlas.snapshot('clearance',root=self.store)['hits'][0]
        first=atlas.page_image(source,2,root=self.store,revision=hit['revision'],selection=hit['selection'])
        self.assertEqual(first['status'],'PAGE_READY',first)
        self.assertTrue(first['selection']['rects']);self.assertEqual(first['selection']['quote'],'clearance')
        text=atlas.source_page(source,2,root=self.store,revision=hit['revision'],selection=hit['selection'])
        self.assertEqual(text['identity'],first['identity']);self.assertEqual(first['identity']['layout'],'ORIGINAL_PAGE')
        cli=self.cli('page',source,2,'--revision',hit['revision'],'--start',hit['selection']['start'],'--end',hit['selection']['end'],'--quote','clearance')
        for key in ('text','identity','revision','selection'):self.assertEqual(cli[key],text[key])
        make_pdf(path,['Cover','Heated context. Rotor clearance is 0.04 mm.']);self.imported(path)
        old=atlas.page_image(source,2,root=self.store,revision=hit['revision'],selection=hit['selection'])
        new=atlas.source_page(source,2,root=self.store)
        self.assertTrue(old['historical']);self.assertEqual(first['visual_digest'],old['visual_digest'])
        self.assertNotEqual(new['revision'],old['revision']);self.assertIn('Cold',old['text']);self.assertIn('Heated',new['text'])
        mismatch=atlas.page_image(source,2,root=self.store,revision=hit['revision'],selection={**hit['selection'],'quote':'wrong'})
        self.assertEqual(mismatch['reason'],'SOURCE_SPAN_MISMATCH')
        missing=self.cli('page',source,2,'--revision','absent',ok=False)
        self.assertEqual(missing['reason'],'SOURCE_REVISION_NOT_FOUND')

    def test_explicit_read_marks_positions_revision_scope_and_cap(self):
        path=self.path/'long.txt';path.write_text('\f'.join('Page '+str(n) for n in range(1,101)),encoding='utf-8')
        source=self.imported(path)['source_id'];revision=atlas.source_page(source,root=self.store)['revision']
        initial=atlas.reader_state(source,revision,root=self.store)
        self.assertEqual((initial['read'],initial['remaining'],initial['page_cap']),(0,100,512))
        atlas.page_image(source,17,root=self.store)
        self.assertEqual(atlas.reader_state(source,revision,root=self.store)['read'],0)
        position={'page':17,'zoom':2.4,'x':0.3,'y':0.6,'text_y':0.5}
        saved=atlas.reader_state(source,revision,root=self.store,position=position,read={'page':17,'read':True})
        self.assertEqual((saved['read'],saved['remaining'],saved['position']),(1,99,position))
        self.assertEqual(self.cli('reader',source,revision)['position'],position)
        path.write_text('Replacement',encoding='utf-8');self.imported(path)
        current=atlas.source_page(source,root=self.store)['revision']
        self.assertEqual(atlas.reader_state(source,current,root=self.store)['read'],0)
        self.assertEqual(atlas.reader_state(source,revision,root=self.store)['position'],position)
        self.assertEqual(atlas.reader_state(source,revision,root=self.store,position={**position,'zoom':float('nan')})['reason'],'READER_POSITION_INVALID')
        path2=self.path/'too-long.txt';path2.write_text('\f'*512,encoding='utf-8')
        rejected=atlas.import_paths([str(path2)],root=self.store)
        self.assertEqual(rejected['results'][0]['reason'],'TEXT_PAGE_LIMIT')
        self.assertEqual(atlas.snapshot(root=self.store)['counts']['sources'],1)

    def test_zip_visible_preview_selection_separate_objects_and_preserved_original(self):
        # Exercise the actual Windows path budget with the same acceptance.
        self.store=self.path/('zip-store-'+'x'*max(0,198-len(str(self.path))-11))
        path=self.path/'batch.zip'
        with zipfile.ZipFile(path,'w') as archive:
            archive.writestr('folder/a.txt','Rotor manual.');archive.writestr('b.md','Table source.');archive.writestr('../escape.txt','bad')
            archive.writestr('program.exe',b'not supported');archive.writestr('skip.txt','Must not import.')
        preview=atlas.zip_list(path)
        self.assertEqual(preview['status'],'ZIP_SELECTION_REQUIRED');self.assertFalse(self.store.exists())
        self.assertFalse(next(r for r in preview['members'] if r['name']=='../escape.txt')['supported'])
        result=atlas.import_zip(path,['folder/a.txt','b.md'],preview['archive_digest'],root=self.store)
        self.assertEqual(result['status'],'IMPORTED',result)
        self.assertEqual((result['imported'],result['errors']),(2,0),result)
        self.assertEqual(len({r['source_id'] for r in result['results']}),2)
        self.assertEqual(atlas.snapshot(root=self.store)['counts']['sources'],2)
        self.assertTrue(any(p.read_bytes()==path.read_bytes() for p in (self.store/'blobs').glob('*.zip')))
        self.assertFalse(atlas.snapshot('Must',root=self.store)['hits'])
        again=atlas.import_zip(path,['folder/a.txt','b.md'],preview['archive_digest'],root=self.store)
        self.assertEqual(again['cached'],2)
        with zipfile.ZipFile(path,'a') as archive:archive.writestr('new.txt','new')
        self.assertEqual(atlas.import_zip(path,['new.txt'],preview['archive_digest'],root=self.store)['reason'],'ZIP_CHANGED_SINCE_SELECTION')
        self.assertFalse(any(p.name.startswith('knowledge-zip-') for p in self.store.iterdir()))

    def test_zip_qml_preview_requires_visible_selection(self):
        path=self.path/'selection.zip'
        with zipfile.ZipFile(path,'w') as archive:archive.writestr('one.txt','First');archive.writestr('two.txt','Second')
        view,root,host,warnings=self.view();root.requestZip(str(path))
        self.wait(lambda:not root.property('importBusy'))
        self.assertEqual(variant(root.property('zipSelected')),[])
        self.assertEqual(atlas.snapshot(root=self.store)['counts']['sources'],0)
        self.assertTrue(root.findChild(QObject,'knowledgeZipSelection').property('visible'))
        root.setProperty('zipSelected',['two.txt']);root.importZip();self.wait(lambda:not root.property('importBusy'))
        self.assertEqual(atlas.snapshot(root=self.store)['counts']['sources'],1)
        self.assertEqual(atlas.snapshot('First',root=self.store)['hits'],[])
        self.assertEqual(warnings,[])

    def test_qml_pinned_region_read_progress_back_position_and_zoom_registration(self):
        path=self.path/'drawing.pdf';cross=make_drawing(path)
        source=self.imported(path)['source_id'];hit=atlas.snapshot('clearance',root=self.store)['hits'][0]
        view,root,host,warnings=self.view();root.selectSearchHit(hit);first=self.page(root)
        self.assertEqual(first['selection']['quote'],'clearance');self.assertEqual(first['revision'],hit['revision'])
        raster=item(root,'knowledgeRasterView');self.wait(lambda:raster.property('imageReady'))
        region=item(root,'knowledgeSourceRegion');self.assertIsNotNone(region)
        image=item(root,'knowledgeRasterImage');viewport=item(root,'knowledgeRasterViewport')
        from PySide6.QtGui import QImage
        from backend.platform_support import local_file_path
        pixels=QImage(str(local_file_path(first['image_url'])))
        cx,cy=round(cross[0]*pixels.width()),round(cross[1]*pixels.height())
        self.assertTrue(any(pixels.pixelColor(cx+dx,cy+dy).lightness()<70 for dx in range(-2,3) for dy in range(-2,3)), 'Technical drawing intersection moved from its original page coordinates')
        rect=[cross[0]-0.03,cross[1]-0.03,0.06,0.06]
        root.selectReaderRegion({'rect':rect});region_page=self.page(root)
        self.assertEqual(region_page['selection']['rect'],rect)
        region=item(root,'knowledgeSourceRegion')
        for zoom in (1,2,4):
            raster.setProperty('zoom',zoom);self.app.processEvents()
            self.assertAlmostEqual(region.x()/image.width(),rect[0],places=5)
            self.assertAlmostEqual(region.y()/image.height(),rect[1],places=5)
        raster.restorePosition({'zoom':3,'x':0.25,'y':0.4});self.wait(lambda:raster.property('imageReady') and raster.property('zoom')==3);QTest.qWait(20)
        self.assertAlmostEqual(raster.property('zoom'),3,places=3,msg='restore setup failed')
        root.markReaderPage();self.assertEqual(variant(root.property('readerProgress'))['read'],1)
        self.assertAlmostEqual(variant(root.property('readerProgress'))['position']['zoom'],3,places=3,msg='saved setup failed')
        root.openPageRevision(source,2,hit['revision']);second=self.page(root)
        self.assertEqual(second['page'],2);self.assertEqual(variant(root.property('readerProgress'))['read'],1)
        root.back();restored=self.page(root);self.assertEqual((restored['page'],restored['revision']),(1,hit['revision']))
        self.wait(lambda:raster.property('imageReady'));QTest.qWait(30)
        position=variant(raster.capturePosition())
        self.assertAlmostEqual(position['zoom'],3,places=3);self.assertAlmostEqual(position['x'],0.25,places=2);self.assertAlmostEqual(position['y'],0.4,places=2)
        raster.zoomAt(1.05,raster.width()/2,raster.height()/2);QTest.qWait(20)
        metrics=variant(root.property('readerMetrics'))
        self.assertIsNotNone(metrics['first_image_ms']);self.assertIsNotNone(metrics['zoom_ms'])
        MEASUREMENTS.append({'scope':'offscreen Qt reader','metrics':metrics,'drawing_registration_zooms':[1,2,4]})
        self.assertEqual(warnings,[])

    def test_text_progress_is_usable_before_cold_image_and_shares_identity(self):
        path=self.path/'progress.pdf';make_pdf(path,['Progress text. Formula x = y + 2.'])
        source=self.imported(path)['source_id'];host=Host(self.store);self.hosts.append(host);events=[]
        host.bridge.pageTextReady.connect(lambda raw:events.append(('text',time.perf_counter(),json.loads(raw))))
        host.bridge.pageReady.connect(lambda raw:events.append(('image',time.perf_counter(),json.loads(raw))))
        self.assertTrue(host.bridge.page(source,1))
        self.wait(lambda:len(events)==2)
        self.assertEqual([entry[0] for entry in events],['text','image'])
        self.assertEqual(events[0][2]['identity'],events[1][2]['identity'])
        self.assertEqual(events[0][2]['text'],events[1][2]['text'])
        self.assertGreater(events[1][1]-events[0][1],0)
        MEASUREMENTS.append({'scope':'worker progress signal ordering','text_to_image_ms':round((events[1][1]-events[0][1])*1000,3)})

    def test_separate_cold_warm_first_text_image_memory_and_ocr(self):
        path=self.path/'perf.pdf';make_pdf(path,['Usable text and formula x = y + 2.',''])
        imported=self.imported(path);source=imported['source_id']
        self.assertIsNotNone(imported['first_usable_text_ms']);self.assertIsNone(imported['first_usable_image_ms'])
        cold=atlas.page_image(source,1,root=self.store);warm=atlas.page_image(source,1,root=self.store)
        self.assertFalse(cold['cached']);self.assertTrue(warm['cached'])
        for value in (cold,warm):self.assertGreaterEqual(value['render_ms'],0);self.assertGreaterEqual(value['text_ready_ms'],0)
        self.assertEqual(cold['memory_scope'],'CALLER_PROCESS_RSS_SAMPLE')
        self.assertGreater(cold['memory_rss_bytes'],0);self.assertGreater(cold['worker_rss_bytes'],0)
        blank=atlas.page_image(source,2,root=self.store);self.assertTrue(blank['needs_ocr']);self.assertEqual(blank['text'],'')
        self.assertEqual(blank['identity']['page'],2)
        MEASUREMENTS.append({'scope':'real bounded PDF worker and cache','first_usable_text_ms':imported['first_usable_text_ms'],
                             'cold_render_ms':cold['render_ms'],'warm_render_ms':warm['render_ms'],
                             'caller_rss_sample_bytes':cold['memory_rss_bytes'],'worker_rss_sample_bytes':cold['worker_rss_bytes']})

    def test_completed_visible_web_pdf_receipt_and_failed_link_no_effect(self):
        downloads=self.path/'downloads';downloads.mkdir();pdf=downloads/'owned.pdf';make_pdf(pdf,['Exact WEB quote on page one.'])
        host=Host(self.store);self.hosts.append(host);results=[];host.bridge.importFinished.connect(lambda raw:results.append(json.loads(raw)))
        receipt={'state':'completed','download_id':'fixture-1','generation':1,'stale':False,'path':str(pdf),
                 'url':'https://example.test/final.pdf','requested_url':'https://example.test/manual.pdf',
                 'source_url':'https://example.test/','mime_type':'application/pdf','received_bytes':pdf.stat().st_size,'total_bytes':pdf.stat().st_size}
        recorded=self.receipt(host,receipt,downloads)
        self.assertEqual(recorded['status'],'WEB_PDF_RECEIPT',recorded);receipt=recorded['receipt']
        self.assertTrue(host.bridge.web_download(json.dumps(receipt),directory=downloads))
        self.wait(lambda:bool(results));result=results[-1];self.assertEqual(result['status'],'IMPORTED',result)
        source=result['results'][0]['source_id'];page=self.cli('page',source,1,'--revision',result['web_pdf']['revision'])
        self.assertIn('Exact WEB quote',page['text']);self.assertEqual(page['original_url'],receipt['requested_url'])
        self.assertEqual(page['identity']['original_digest'],receipt['download_digest'])
        self.assertFalse(host.bridge.web_download(json.dumps(receipt),directory=downloads))
        self.assertFalse(host.bridge.web_download(json.dumps({**receipt,'download_id':'fixture-stale','stale':True}),directory=downloads))
        self.assertEqual(results[-1]['reason'],'WEB_PDF_DOWNLOAD_FAILED')
        self.assertFalse(host.bridge.web_download(json.dumps({**receipt,'download_id':'fixture-broken','state':'interrupted'}),directory=downloads))
        self.assertEqual(atlas.snapshot(root=self.store)['counts']['sources'],1)
        fake=downloads/'broken.pdf';fake.write_text('<html>404</html>',encoding='utf-8')
        self.assertFalse(host.bridge.web_download(json.dumps({**receipt,'download_id':'fixture-html','path':str(fake),'received_bytes':fake.stat().st_size}),directory=downloads))
        original=pdf.read_bytes()
        replacement={**receipt,'download_id':'fixture-replaced'};replacement.pop('download_digest',None)
        frozen=self.receipt(host,replacement,downloads)['receipt']
        modified=bytearray(original);modified[-2]=modified[-2]^1;pdf.write_bytes(modified)
        before=len(results)
        self.assertTrue(host.bridge.web_download(json.dumps(frozen),directory=downloads))
        self.wait(lambda:len(results)>before)
        self.assertEqual(results[-1]['reason'],'WEB_PDF_SOURCE_CHANGED','Same-sized replacement must not be imported under the completed receipt')
        pdf.write_bytes(original)

    def test_web_receipt_qml_explicit_open_and_broken_link_message(self):
        from PySide6.QtQml import QQmlApplicationEngine
        directory=self.path/'web-download';directory.mkdir();pdf=directory/'page.pdf';make_pdf(pdf,['Visible WEB handoff exact quote.'])
        host=WebReceiptHost(self.store,directory);self.hosts.append(host);events=[];host.bridge.importFinished.connect(lambda value:events.append(json.loads(value)))
        engine=QQmlApplicationEngine();self.engines.append(engine);engine.rootContext().setContextProperty('readerWebHost',host)
        warnings=[];engine.warnings.connect(lambda errors:warnings.extend(error.toString() for error in errors))
        source='''import QtQuick
import QtQuick.Window
Window {
    width:900;height:650;visible:false
    property var surfaceHost:readerWebHost
    property QtObject workspace:QtObject { property string current:"WEB";function setHostKind(value){current=value} }
    WebPane { id:page;objectName:"readerTestWebPane";anchors.fill:parent;wantEngine:false }
}'''
        engine.loadData(source.encode('utf-8'),QUrl.fromLocalFile(str(PROJECT/'qml/components/ReaderWebFixture.qml')))
        self.assertTrue(engine.rootObjects(),warnings);window=engine.rootObjects()[0];pane=window.findChild(QObject,'readerTestWebPane')
        receipt={'state':'interrupted','download_id':'web-ui-1','generation':1,'stale':False,'path':str(pdf),'url':'https://example.test/manual.pdf',
                 'requested_url':'https://example.test/manual.pdf','source_url':'https://example.test/','mime_type':'application/pdf',
                 'received_bytes':pdf.stat().st_size,'total_bytes':pdf.stat().st_size}
        pane.acceptPdfDownload(receipt);self.app.processEvents()
        self.assertIn('kunde inte',pane.property('pdfNotice'))
        self.assertFalse(window.findChild(QObject,'webKnowledgeOpenPdf').property('enabled'))
        pane.acceptPdfDownload({**receipt,'state':'cancelled','path':'','mime_type':''})
        self.assertIn('kunde inte',pane.property('pdfNotice'))
        self.assertEqual(atlas.snapshot(root=self.store)['counts']['sources'],0)
        receipt['state']='completed';pane.acceptPdfDownload(receipt)
        self.wait(lambda:(variant(pane.property('pdfDownload')) or {}).get('state')=='completed')
        self.assertTrue(variant(pane.property('pdfDownload'))['download_id'].startswith(pane.property('_pageSession')+':'))
        self.assertEqual(pane.property('loadState'),'PASS');self.assertTrue(pane.importDownloadedPdf())
        self.wait(lambda:bool(events));self.assertEqual(events[-1]['status'],'IMPORTED',events)
        self.assertEqual(window.property('workspace').property('current'),'KNOWLEDGE')
        source_id=events[-1]['web_pdf']['source_id'];self.assertIn('exact quote',self.cli('page',source_id,1)['text'])
        # Force add_done_callback to run synchronously in the GUI caller.
        # No worker function is evaluated by this already-completed Future.
        from concurrent.futures import Future
        from unittest.mock import patch
        complete=Future()
        ready=variant(pane.property('pdfDownload')).copy();ready['download_id']=pane.property('_pageSession')+':immediate'
        complete.set_result({'status':'WEB_PDF_RECEIPT','receipt':ready})
        immediate={**receipt,'download_id':'immediate'}
        with patch.object(host.bridge._pool,'submit',return_value=complete):pane.acceptPdfDownload(immediate)
        self.assertEqual(variant(pane.property('pdfDownload'))['state'],'completed')
        self.assertEqual(warnings,[])


    def test_non_bmp_search_span_uses_textedit_utf16_and_cli_codepoints(self):
        path=self.path/'unicode.txt';path.write_text('🧭 note. Exact clearance at source.\fNext original page.',encoding='utf-8')
        source=self.imported(path)['source_id'];hit=atlas.snapshot('clearance',root=self.store)['hits'][0]
        view,root,host,warnings=self.view();root.selectSearchHit(hit);page=self.page(root)
        field=item(root,'knowledgeSourceText')
        self.wait(lambda:field.property('selectedText')=='clearance')
        self.assertEqual(field.property('selectionStart'),hit['selection']['start']+1)
        cli=self.cli('page',source,1,'--revision',hit['revision'],'--start',hit['selection']['start'],'--end',hit['selection']['end'],'--quote','clearance')
        self.assertEqual(cli['selection']['quote'],field.property('selectedText'));self.assertEqual(warnings,[])
        field.select(0,2)
        position=variant(root.readerPosition())
        self.assertEqual(position['selection'],{'start':0,'end':1,'quote':'🧭'})
        root.markReaderPage();self.assertEqual(variant(root.property('readerProgress'))['position']['selection'],position['selection'])
        root.openPageRevision(source,2,hit['revision']);self.page(root);root.back();self.page(root)
        self.wait(lambda:field.property('selectedText')=='🧭')
        self.assertEqual((field.property('selectionStart'),field.property('selectionEnd')),(0,2))
        self.assertEqual(warnings,[])


if __name__=='__main__':unittest.main()
