"""Real Qt pixels: transparent PDF ink gets paper, transparent artwork keeps alpha."""
from __future__ import annotations
import hashlib
from pathlib import Path
import unittest
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QFont, QFontDatabase, QImage, QPainter, QPageSize, QPdfWriter
from PySide6.QtTest import QTest
from tests import test_knowledge_reader as reader
from backend import knowledge_atlas as atlas
from backend.platform_support import local_file_path

PROJECT = reader.PROJECT


class PaperTests(unittest.TestCase):
    setUpClass = classmethod(reader.ReaderTests.setUpClass.__func__)
    setUp = reader.ReaderTests.setUp
    tearDown = reader.ReaderTests.tearDown
    imported = reader.ReaderTests.imported
    wait = reader.ReaderTests.wait
    view = reader.ReaderTests.view
    page = reader.ReaderTests.page

    def pdf(self, path):
        ident = QFontDatabase.addApplicationFont('C:/Windows/Fonts/arial.ttf')
        families = QFontDatabase.applicationFontFamilies(ident)
        self.assertTrue(families)
        writer = QPdfWriter(str(path));writer.setResolution(72);writer.setPageSize(QPageSize(QPageSize.A4))
        painter = QPainter(writer);painter.setPen(Qt.black);painter.setFont(QFont(families[0], 24))
        for n in (1, 2):
            if n == 2:writer.newPage()
            painter.drawText(QRectF(60, 300, 450, 90), Qt.TextWordWrap, 'Original black ink page ' + str(n))
            painter.drawLine(80, 450, 400, 450)
        painter.end();del painter,writer

    def scene(self, view, root):
        raster = reader.item(root, 'knowledgeRasterView')
        self.wait(lambda:raster.property('imageReady'))
        QTest.qWait(50)
        return raster, reader.item(root, 'knowledgeRasterImage'), view.grabWindow()

    def image_crop(self, image, frame):
        point = image.mapToScene(QPointF(0, 0))
        ratio = frame.devicePixelRatio()
        return frame.copy(round(point.x()*ratio),round(point.y()*ratio),round(image.width()*ratio),round(image.height()*ratio))

    def test_native_pdf_black_ink_visible_on_paper_without_mutating_raster(self):
        path=self.path/'paper.pdf';self.pdf(path);source=self.imported(path)['source_id']
        view,root,host,warnings=self.view();root.openPage(source,2);page=self.page(root)
        rawpath=local_file_path(page['image_url']);raw=QImage(str(rawpath));digest=hashlib.sha256(Path(rawpath).read_bytes()).hexdigest()
        self.assertEqual(raw.pixelColor(0,0).alpha(),0,'Real PDF renderer input must retain transparent paper for this regression')
        raster,image,frame=self.scene(view,root);crop=self.image_crop(image,frame)
        self.assertFalse(crop.isNull());self.assertGreater(crop.pixelColor(crop.width()//2,crop.height()//2).lightness(),240)
        black=sum(crop.pixelColor(x,y).lightness()<70 for y in range(crop.height()) for x in range(crop.width()))
        white=sum(crop.pixelColor(x,y).lightness()>240 for y in range(0,crop.height(),3) for x in range(0,crop.width(),3))
        self.assertGreater(black,100,'Black original ink must actually render above paper')
        self.assertGreater(white,crop.width()*crop.height()/12)
        self.assertEqual(page['page_surface'],'PDF_DEFAULT_WHITE')
        self.assertEqual(hashlib.sha256(Path(rawpath).read_bytes()).hexdigest(),digest)
        self.assertEqual(warnings,[])

    def test_pdf_reader_content_fits_between_existing_controls(self):
        path=self.path/'two.pdf';self.pdf(path);source=self.imported(path)['source_id']
        view,root,host,warnings=self.view();root.openPage(source,1);self.page(root)
        raster,image,frame=self.scene(view,root)
        tools=reader.item(root,'knowledgeReaderTools');toggle=reader.item(root,'knowledgePageTextToggle')
        tools_point=tools.mapToScene(QPointF(0,tools.height()));raster_point=raster.mapToScene(QPointF(0,0))
        self.assertGreaterEqual(raster_point.y(),tools_point.y()-1)
        before=(toggle.x(),toggle.y(),toggle.width(),toggle.height())
        root.openPage(source,2);page=self.page(root);self.scene(view,root)
        self.assertEqual(page['page'],2);self.assertEqual((toggle.x(),toggle.y(),toggle.width(),toggle.height()),before)
        self.assertEqual(warnings,[])

    def test_transparent_artwork_keeps_canvas_and_original_alpha(self):
        path=self.path/'art.png';image=QImage(160,160,QImage.Format_ARGB32);image.fill(Qt.transparent)
        painter=QPainter(image);painter.fillRect(60,60,40,40,Qt.red);painter.end();image.save(str(path))
        source=self.imported(path)['source_id'];view,root,host,warnings=self.view();root.openPage(source,1);page=self.page(root)
        self.assertEqual(page['page_surface'],'SOURCE_IMAGE_ALPHA')
        raster,image,frame=self.scene(view,root);crop=self.image_crop(image,frame)
        self.assertLess(crop.pixelColor(4,4).lightness(),100)
        self.assertFalse(raster.property('pdfPaper'));self.assertEqual(warnings,[])

    def test_original_comparison_uses_same_paper_and_preserves_exact_source(self):
        path=self.path/'compare.pdf';self.pdf(path);source=self.imported(path)['source_id']
        first=atlas.source_page(source,1,root=self.store)
        comparison=atlas.compare_revisions({'source_id':source,'page':1,'revision':first['revision'],'quote':'Original'},root=self.store)
        self.assertEqual(comparison['status'],'COMPARISON_READY',comparison)
        self.assertEqual(comparison['saved']['page_surface'],'PDF_DEFAULT_WHITE')
        view,root,host,warnings=self.view();root.setProperty('comparisonResult',comparison)
        dialog=root.findChild(reader.QObject,'knowledgeComparisonDialog');self.assertIsNotNone(dialog);dialog.open()
        content=dialog.property('contentItem')
        self.wait(lambda:reader.item(content,'knowledgeComparisonSavedImage') is not None)
        saved=reader.item(content,'knowledgeComparisonSavedImage');current=reader.item(content,'knowledgeComparisonCurrentImage')
        # QQuickImageBase::Status has no Python converter on installed PySide6;
        # these real QML underlays become visible only after Image.Ready.
        saved_paper=reader.item(content,'knowledgeComparisonSavedPaper');current_paper=reader.item(content,'knowledgeComparisonCurrentPaper')
        self.wait(lambda:saved_paper.isVisible() and current_paper.isVisible())
        QTest.qWait(50);frame=view.grabWindow()
        for image in (saved,current):
            crop=self.image_crop(image,frame)
            self.assertFalse(crop.isNull());self.assertGreater(crop.pixelColor(crop.width()//2,min(20,crop.height()-1)).lightness(),240)
        self.assertEqual(atlas.source_page(source,1,root=self.store)['identity'],first['identity']);dialog.close()
        self.assertEqual(warnings,[])

    def test_failed_image_hides_paper_instead_of_showing_old_page(self):
        path=self.path/'valid.pdf';self.pdf(path);source=self.imported(path)['source_id']
        view,root,host,warnings=self.view();root.openPage(source,1);self.page(root);raster,_,_=self.scene(view,root)
        paper=reader.item(root,'knowledgePdfPaper');self.assertTrue(paper.isVisible())
        raster.setProperty('imageSource',(self.path/'missing.png').as_uri())
        self.wait(lambda:not raster.property('imageReady'))
        self.assertFalse(paper.isVisible())

    def test_composed_field_buttons_wrap_inside_compact_reader_without_covering_text(self):
        path=self.path/'compact.pdf';self.pdf(path);source=self.imported(path)['source_id']
        view,root,host,warnings=self.view();root.openPage(source,1);self.page(root)
        root.setProperty('pageTextMode',True)
        for width in (790,600,980):
            view.resize(width,800);QTest.qWait(50)
            tools=reader.item(root,'knowledgeReaderTools');stage=tools.parentItem()
            text=reader.item(root,'knowledgeSourceTextViewport')
            self.assertGreaterEqual(text.y(),tools.y()+tools.height()+7)
            for name in ('knowledgeFieldLabelSelection','knowledgeFieldValueSelection','knowledgeReaderMetrics'):
                button=reader.item(root,name);self.assertIsNotNone(button,'This integration case requires the composed fields proposal')
                self.assertTrue(button.isVisible())
                point=button.mapToItem(stage,QPointF(0,0))
                self.assertGreaterEqual(point.x(),0)
                self.assertLessEqual(point.x()+button.width(),stage.width()+1)
                self.assertLessEqual(point.y()+button.height(),text.y()-7)
        self.assertEqual(warnings,[])


if __name__=='__main__':unittest.main()
