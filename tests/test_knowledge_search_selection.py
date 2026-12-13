"""Actual PDF/OCR search -> raster -> Text -> field capture regression."""
from pathlib import Path
import unittest
from PySide6.QtCore import QUrl,Qt,QPoint
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
from PIL import Image,ImageDraw,ImageFont
from backend import knowledge_atlas as atlas,knowledge_fields as fields
from tests.test_knowledge_fields import FieldTests,FieldHost,make_pdf,variant,item

class SearchSelectionTests(FieldTests):
    def surface(self):
        host=FieldHost(self.store);self.hosts.append(host);view=QQuickView();warnings=[]
        view.engine().warnings.connect(lambda errors:warnings.extend(e.toString() for e in errors))
        view.setResizeMode(QQuickView.SizeRootObjectToView)
        view.setSource(QUrl.fromLocalFile(str(Path(__file__).resolve().parents[1]/'qml/components/KnowledgeSurface.qml')))
        self.assertEqual(view.status(),QQuickView.Ready,[e.toString() for e in view.errors()]);root=view.rootObject();root.setProperty('surfaceHost',host)
        view.resize(1280,800);view.show();self.views.append(view);return root,view,warnings
    def toggle(self,root,view):
        button=item(root,'knowledgePageTextToggle');self.assertIsNotNone(button)
        point=button.mapToScene(button.boundingRect().center());QTest.mouseClick(view,Qt.LeftButton,Qt.NoModifier,QPoint(round(point.x()),round(point.y())))
        self.app.processEvents();QTest.qWait(20)
    def test_native_pdf_search_raster_text_toggle_retains_exact_field_label_and_value(self):
        path=self.path/'table.pdf';make_pdf(path);page=self.imported(path)
        hit=next(h for h in atlas.snapshot('Total',root=self.store)['hits'] if h['source_id']==page['source_id'])
        root,view,warnings=self.surface();root.selectSearchHit(hit);self.wait(lambda:not root.property('pageBusy'))
        opened=variant(root.property('pageView'));self.assertEqual(opened['status'],'PAGE_READY');self.assertFalse(root.property('showingText'));self.assertTrue(opened['selection']['rects'])
        self.toggle(root,view);self.assertTrue(root.property('showingText'));text=item(root,'knowledgeSourceText')
        self.assertEqual(text.property('selectedText'),hit['selection']['quote']);self.assertTrue(root.fieldCapture('label'),root.property('fieldNotice'))
        label=variant(root.property('fieldLabelSpan'));self.assertEqual(label['start'],hit['selection']['start']);self.assertEqual(label['quote'],'Total')
        p=self.proposal(page);span=p['value_span'];text.select(root.readerTextOffset(span['start']),root.readerTextOffset(span['end']));self.assertTrue(root.fieldCapture('value'))
        self.toggle(root,view);self.assertFalse(root.property('showingText'));self.toggle(root,view);self.assertTrue(root.property('showingText'));self.assertEqual(text.property('selectedText'),'120,00')
        self.assertEqual(variant(root.property('fieldValueSpan')),span)
        checked=fields.check(p,root=self.store);self.assertEqual(checked['assessment']['row_association']['status'],'MATCH');self.assertEqual(checked['assessment']['normalization']['status'],'MATCH')
        self.assertFalse(warnings,warnings)
    def test_ocr_search_text_toggle_retains_word_region_and_original_layer(self):
        path=self.path/'scan.png';image=Image.new('RGB',(960,300),'white');draw=ImageDraw.Draw(image);font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',42)
        draw.text((40,60),'Subtotal 120,00',font=font,fill='black');draw.text((40,180),'Total 120,00',font=font,fill='black');image.save(path)
        page=self.imported(path);recognized=atlas.recognize_ocr(page['source_id'],1,root=self.store,revision=page['revision'],language='sv-SE');self.assertEqual(recognized['status'],'OCR_READY',recognized)
        hit=next(h for h in atlas.snapshot('Total',root=self.store)['hits'] if h['source_id']==page['source_id'] and h.get('text_layer')=='OCR')
        root,view,warnings=self.surface();root.selectSearchHit(hit);self.wait(lambda:not root.property('pageBusy'));before=variant(root.property('pageView'))
        self.assertFalse(root.property('showingText'));self.assertTrue(before['selection']['polygons'])
        self.toggle(root,view);text=item(root,'knowledgeSourceText');self.assertEqual(text.property('selectedText'),hit['selection']['quote']);self.assertTrue(root.fieldCapture('label'))
        self.toggle(root,view);after=variant(root.property('pageView'));self.assertEqual(after['selection']['polygons'],before['selection']['polygons']);self.assertEqual(after['original_text'],before['original_text']);self.assertEqual(after['text_layer'],'OCR');self.assertEqual(after['ocr']['ocr_revision'],recognized['ocr']['ocr_revision'])
        self.assertFalse(warnings,warnings)

def load_tests(loader,tests,pattern):return unittest.TestSuite(SearchSelectionTests(n) for n in sorted(SearchSelectionTests.__dict__) if n.startswith('test_'))
