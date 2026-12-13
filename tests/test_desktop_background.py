"""Local optional background, real Qt cropping and original SETTINGS wiring."""
from __future__ import annotations

import json
import os
from pathlib import Path
import unittest

from backend import desktop_settings
from tests import test_settings_controls as controls


class DesktopBackgroundTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        controls.SettingsControlsTests.setUpClass.__func__(cls)

    setUp = controls.SettingsControlsTests.setUp
    tearDown = controls.SettingsControlsTests.tearDown
    process = controls.SettingsControlsTests.process
    qml = controls.SettingsControlsTests.qml
    items = controls.SettingsControlsTests.items
    child = controls.SettingsControlsTests.child
    eval = controls.SettingsControlsTests.eval
    keys = controls.SettingsControlsTests.keys
    mouse = controls.SettingsControlsTests.mouse

    def wait(self, predicate):
        from PySide6.QtTest import QTest
        for _ in range(100):
            if predicate(): return
            QTest.qWait(20)
        self.fail('Owned Qt background did not reach expected state')

    def test_only_local_raster_paths_roundtrip_and_missing_file_remains_explicit(self):
        path=self.scratch/'own image #1.png'
        uri=path.as_uri()
        self.assertEqual(desktop_settings.background_image_source(str(path)), uri)
        self.assertEqual(desktop_settings.background_image_source(uri), uri)
        for raw in ('https://example.invalid/x.png','file://server/share/x.png',
                    '//server/share/x.png',r'\\server\share\x.png','relative.png',
                    'file:///C:/x%00.png','file:///C:/x.png?remote=1',None,4,
                    str(self.scratch/'not-image.qml')):
            with self.subTest(raw=raw): self.assertEqual(desktop_settings.background_image_source(raw),'')
        target=self.scratch/'own-background-settings.json'
        desktop_settings.save_settings({'backgroundImage':str(path)},target)
        self.assertEqual(desktop_settings.load_settings(target)['backgroundImage'],uri)
        self.assertFalse(path.exists())
        desktop_settings.save_settings({'backgroundImage':''},target)
        self.assertEqual(desktop_settings.load_settings(target)['backgroundImage'],'')

    def test_actual_background_crops_multiple_ratios_and_keeps_opaque_panel_ink(self):
        from PySide6.QtGui import QImage,QColor
        image=QImage(600,300,QImage.Format_RGB32)
        image.fill(QColor('#00ff00'))
        for x in range(150):
            for y in range(300):
                image.setPixelColor(x,y,QColor('#ff0000'))
                image.setPixelColor(599-x,y,QColor('#0000ff'))
        path=self.scratch/'crop-original.png';self.assertTrue(image.save(str(path)))
        window=self.qml('''import QtQuick
import QtQuick.Window
import "components" as GG
Window { width:400;height:200;visible:true
 GG.DesktopBackground {objectName:"background";anchors.fill:parent}
 GG.GgFrame {objectName:"panel";x:10;y:10;width:120;height:65;backgroundColor:GG.GGTheme.panel
  GG.GGText {objectName:"originalInk";text:"Samma tema";color:GG.GGTheme.text}
 }
}''')
        background=self.child(window,'background');picture=self.child(window,'desktopBackgroundImage')
        ink=self.child(window,'originalInk').property('color')
        panel=self.child(window,'panel').property('backgroundColor')
        background.setProperty('imageSource',path.as_uri())
        self.wait(lambda:background.property('imageState')=='READY')
        for width,height in ((400,200),(200,400),(300,300)):
            window.setWidth(width);window.setHeight(height);self.process()
            self.assertGreaterEqual(picture.property('paintedWidth')+.01,width)
            self.assertGreaterEqual(picture.property('paintedHeight')+.01,height)
            frame=window.grabWindow();self.assertFalse(frame.isNull())
            pixel=frame.pixelColor(width//2,height-10)
            self.assertLess(max(pixel.red(),pixel.green(),pixel.blue()),90,'Backdrop was not dimmed')
            self.assertEqual(self.child(window,'originalInk').property('color'),ink)
            self.assertEqual(self.child(window,'panel').property('backgroundColor'),panel)
        background.setProperty('imageSource','https://example.invalid/not-requested.png');self.process()
        self.assertEqual(picture.property('source').toString(),'')
        self.assertEqual(background.property('imageState'),'ERROR')
        background.setProperty('imageSource','');self.process()
        self.assertEqual(background.property('imageState'),'OFF')
        background.setProperty('baseColor',QColor('#f4f4f4'));self.process()
        self.assertEqual(window.grabWindow().pixelColor(window.width()-5,window.height()-5),QColor('#f4f4f4'))

    def test_existing_settings_surface_requests_apply_and_clear_with_owner_binding(self):
        from PySide6.QtCore import Qt
        window=self.qml('''import QtQuick
import QtQuick.Window
import "components" as GG
Window {id:owner;width:700;height:900;visible:true;property string chosen:"";property int calls:0
 GG.SettingsSurface {objectName:"settings";width:parent.width;height:parent.height;section:"APPEARANCE"
  backgroundImage:owner.chosen;backgroundImageState:owner.chosen?"READY":"OFF"
  onBackgroundImageChangedByUser:function(value){owner.chosen=value;owner.calls++}
 }
}''')
        field=self.child(window,'settingsBackgroundPath')
        field.setProperty('text',str(self.scratch/'my image.png'))
        self.keys(field,Qt.Key_Return)
        self.assertEqual(window.property('chosen'),str(self.scratch/'my image.png'))
        self.assertEqual(window.property('calls'),1)
        self.mouse(window,self.child(window,'settingsBackgroundClear'))
        self.assertEqual(window.property('chosen'),'')
        self.assertEqual(window.property('calls'),2)
        self.assertEqual(field.property('text'),'')
        self.assertIn('Ingen bakgrundsbild',self.child(window,'settingsBackgroundStatus').property('text'))
        # The same SETTINGS instance must observe choices made through its
        # other normal owner route after clearing a draft.
        window.setProperty('chosen',(self.scratch/'other choice.png').as_uri());self.process()
        self.assertEqual(field.property('text'),window.property('chosen'))
        self.assertEqual(window.property('calls'),2)


if __name__=='__main__': unittest.main()
