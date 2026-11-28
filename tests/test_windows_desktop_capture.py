"""Source selection, pixel mapping and fresh-window capture boundaries."""
import json
import time
import unittest
from unittest.mock import patch

from PIL import Image
from backend import live_vision,windows_vision
from backend.windows_desktop_capture import NoNewDesktopFrame


class WindowSource:
    size=(1920,1080)
    def __init__(self):self.closed=False;self.captured_at=None;self.calls=0
    def grab(self,*,bbox):
        self.captured_at=time.monotonic();self.calls+=1
        return Image.new('RGB',(bbox[2]-bbox[0],bbox[3]-bbox[1]),'#198d51')
    def metadata(self,region=None):
        x,y,w,h=region or [0,0,*self.size]
        return {'target':'desktop','provider':'windows-window-capture','source_size':[w,h],
            'source_position':[430+x,200+y],
            'image_to_window':{'coordinate_space':'GG window client logical pixels',
                'scale':[2/3,2/3],'offset':[x*2/3,y*2/3]}}
    def close(self):self.closed=True


class DesktopCaptureTests(unittest.TestCase):
    def test_native_rgbx_mapping_decodes_pixels_without_qimage_conversion(self):
        from PySide6.QtGui import QImage, QColor
        from PySide6.QtMultimedia import QVideoFrame
        from backend.windows_desktop_capture import _rgb_image
        native=QImage(4,3,QImage.Format.Format_RGBX8888)
        native.fill(QColor('#123456'))
        frame=QVideoFrame(native)
        with _rgb_image(frame) as decoded:
            self.assertEqual(decoded.size,(4,3))
            self.assertEqual(decoded.getpixel((2,1)),(18,52,86))
        self.assertFalse(frame.isMapped())

    def test_default_is_gg_window_and_crop_maps_only_to_gg_input(self):
        source=WindowSource()
        with patch('backend.windows_desktop_capture.DesktopGrabber',return_value=source), \
                patch.object(windows_vision,'_screen_size',side_effect=AssertionError('screen must not be queried')):
            result=windows_vision.capture({'op':'frame','region':[100,50,300,200]})
        self.assertTrue(source.closed)
        parts=live_vision.image_parts(result,crop=[30,20,100,80]);meta=json.loads(parts[0]['text'])
        self.assertEqual(meta['target'],'desktop');self.assertNotIn('image_to_monitor',meta)
        self.assertAlmostEqual(meta['image_to_window']['offset'][0],130*2/3)
        self.assertAlmostEqual(meta['image_to_window']['offset'][1],70*2/3)
        self.assertEqual(meta['image_to_window']['scale'],[2/3,2/3])

    def test_unavailable_window_never_falls_back_to_screen(self):
        with patch('backend.windows_desktop_capture.DesktopGrabber',side_effect=RuntimeError('GG_DESKTOP_WINDOW_UNAVAILABLE')), \
                patch('PIL.ImageGrab.grab') as screen:
            with self.assertRaisesRegex(RuntimeError,'GG_DESKTOP_WINDOW_UNAVAILABLE'):
                windows_vision.capture({'op':'frame'})
        screen.assert_not_called()

    def test_static_window_clip_reports_only_current_request_frame(self):
        source=WindowSource();grab=source.grab
        def once(**args):
            if source.calls:raise NoNewDesktopFrame('GG_DESKTOP_NO_NEW_FRAME')
            return grab(**args)
        source.grab=once
        with patch('backend.windows_desktop_capture.DesktopGrabber',return_value=source):
            result=windows_vision.capture({'op':'clip','seconds':.2,'fps':25})
        self.assertTrue(source.closed);self.assertTrue(result['source_idle'])
        self.assertEqual(result['frame_count'],1);self.assertEqual(result['received_fps'],0)
        meta=json.loads(live_vision.image_parts(result,sequence=True)[0]['text'])
        self.assertNotIn('image_to_window',meta);self.assertIn('source_to_window',meta)

    def test_capture_error_still_closes_window_source(self):
        source=WindowSource()
        source.grab=lambda **args:(_ for _ in ()).throw(RuntimeError('GG_DESKTOP_TARGET_CHANGED'))
        with patch('backend.windows_desktop_capture.DesktopGrabber',return_value=source):
            with self.assertRaisesRegex(RuntimeError,'GG_DESKTOP_TARGET_CHANGED'):
                windows_vision.capture({'op':'frame'})
        self.assertTrue(source.closed)
