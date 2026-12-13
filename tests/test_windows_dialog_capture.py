"""Explicit GG-owned title selection; no live desktop capture or input."""
import base64
import ctypes
import io
import json
from pathlib import Path
import runpy
import time
import unittest
from unittest.mock import patch

from PIL import Image
from backend import windows_desktop_capture as desktop, windows_vision as vision, live_vision
from backend import windows_vision_activity as activity

TITLE = 'Owned package export - GG AI Desktop'


class Api:
    def __init__(self):
        self.windows = {10: desktop.WINDOW_TITLE, 20: TITLE}
        self.pids = {10: 100, 20: 100}
        self.owners = {20: 10}
        self.hidden = set()
        self.minimized = set()
        self.owner_calls = 0

    def EnumWindows(self, callback, unused):
        for handle in self.windows:
            callback(handle, 0)
        return True

    def GetWindowTextW(self, handle, output, count):
        output.value = self.windows[handle]
        return len(output.value)

    def IsWindow(self, handle): return handle in self.windows
    def IsWindowVisible(self, handle): return handle not in self.hidden
    def IsIconic(self, handle): return handle in self.minimized
    def GetWindowThreadProcessId(self, handle, output):
        output._obj.value = self.pids[handle]
        return 1

    def GetWindow(self, handle, kind):
        assert kind == 4
        self.owner_calls += 1
        return self.owners.get(handle, 0)

    def GetClientRect(self, handle, output):
        output._obj.left, output._obj.top = 0, 0
        output._obj.right, output._obj.bottom = 320, 200
        return True

    def GetWindowRect(self, handle, output):
        output._obj.left, output._obj.top = 100, 100
        output._obj.right, output._obj.bottom = 420, 300
        return True

    def ClientToScreen(self, handle, output):
        output._obj.x += 100
        output._obj.y += 100
        return True

    def GetDpiForWindow(self, handle): return 144


class Dwm:
    def DwmGetWindowAttribute(self, handle, code, output, size):
        output._obj.left, output._obj.top = 100, 100
        output._obj.right, output._obj.bottom = 420, 300
        return 0


def window(api=None, title=TITLE):
    value = desktop._Window.__new__(desktop._Window)
    value.api, value.dwm = api or Api(), Dwm()
    value.callback = lambda callback: callback
    value.requested_title = title
    value._anchor = None
    value.handle = value.title = None
    return value


class Source:
    size = (320, 200)
    def __init__(self): self.closed = False; self.captured_at = None
    def grab(self, *, bbox):
        self.captured_at = time.monotonic()
        return Image.new('RGB', (bbox[2] - bbox[0], bbox[3] - bbox[1]), '#198d51')
    def close(self): self.closed = True
    def metadata(self, region=None):
        x, y, width, height = region or [0, 0, *self.size]
        return dict(target='desktop', provider='windows-window-capture',
            window_title=TITLE, window_role='dialog', source_size=[width, height],
            source_position=[100 + x, 100 + y],
            image_to_window=dict(coordinate_space='selected GG window client logical pixels',
                window_title=TITLE, scale=[2/3, 2/3], offset=[x*2/3, y*2/3]))


class DialogEyesTests(unittest.TestCase):
    def test_exact_title_reaches_window_source_and_ram_frame(self):
        source = Source()
        with patch.object(desktop, 'DesktopGrabber', return_value=source) as ctor, \
                patch('PIL.ImageGrab.grab', side_effect=AssertionError('SCREEN_FALLBACK')):
            result = vision.capture(dict(op='frame', window_title=TITLE, region=[10, 15, 120, 80]))
        ctor.assert_called_once_with(window_title=TITLE)
        self.assertTrue(source.closed)
        self.assertEqual(result['window_title'], TITLE)
        self.assertEqual(result['window_role'], 'dialog')
        self.assertEqual(result['storage'], 'RAM')
        self.assertFalse(result['retained_after_request'])
        self.assertLessEqual(result['buffer_bytes'], result['buffer_limit_bytes'])
        with Image.open(io.BytesIO(base64.b64decode(result['frames'][0]['jpeg']))) as decoded:
            self.assertEqual(decoded.size, (120, 80))
        parts = live_vision.image_parts(result, crop=[3, 4, 60, 40])
        mapping = json.loads(parts[0]['text'])['image_to_window']
        self.assertEqual(mapping['window_title'], TITLE)
        self.assertAlmostEqual(mapping['offset'][0], 13*2/3)
        self.assertAlmostEqual(mapping['offset'][1], 19*2/3)

    def test_invalid_title_screen_or_public_handle_fails_before_constructor(self):
        bad = [dict(window_title=''), dict(window_title=' '), dict(window_title='x'*256),
            dict(window_title=1), dict(window_title='x\n'), dict(window_title='x\u0085'),
            dict(window_title='x\u202e'), dict(window_title='x\u200b'),
            dict(window_title=TITLE, target='screen'), dict(hwnd=20), dict(pid=100)]
        with patch.object(desktop, 'DesktopGrabber') as ctor:
            for args in bad:
                with self.subTest(args=args), self.assertRaises(ValueError):
                    vision.capture(dict(op='frame', **args))
        ctor.assert_not_called()

    def test_native_snapshot_selects_same_process_owned_dialog_and_keeps_default(self):
        with patch.object(desktop, '_project_process', return_value=12.5) as verify:
            selected = window(); first = selected.snapshot()
            self.assertEqual(first[0], 20)
            self.assertEqual(selected.title, TITLE)
            self.assertEqual(selected.snapshot(), first)
            main = window(title=None)
            self.assertEqual(main.snapshot()[0], 10)
            self.assertTrue(verify.called)

    def test_ambiguous_unowned_hidden_minimized_and_unverified_are_rejected(self):
        cases = []
        duplicate = Api(); duplicate.windows[30] = TITLE; cases.append((duplicate, 'NOT_UNIQUE'))
        foreign = Api(); foreign.pids[20] = 101; cases.append((foreign, 'UNOWNED'))
        orphan = Api(); orphan.owners.clear(); cases.append((orphan, 'UNOWNED'))
        hidden = Api(); hidden.hidden.add(20); cases.append((hidden, 'UNAVAILABLE'))
        minimized = Api(); minimized.minimized.add(20); cases.append((minimized, 'UNAVAILABLE'))
        with patch.object(desktop, '_project_process', return_value=12.5):
            for api, reason in cases:
                with self.subTest(reason=reason), self.assertRaisesRegex(RuntimeError, reason):
                    window(api).snapshot()
        with patch.object(desktop, '_project_process', side_effect=RuntimeError('GG_DESKTOP_PROCESS_UNVERIFIED')):
            with self.assertRaisesRegex(RuntimeError, 'PROCESS_UNVERIFIED'):
                window().snapshot()

    def test_owner_cycles_are_bounded_and_root_or_dialog_replacement_fails(self):
        api = Api(); api.owners = {20: 21, 21: 20}; api.pids[21] = 100
        with patch.object(desktop, '_project_process', return_value=12.5):
            with self.assertRaisesRegex(RuntimeError, 'UNOWNED'):
                window(api).snapshot()
            self.assertLessEqual(api.owner_calls, 64)
            target = window(); target.snapshot(); target.api.hidden.add(20)
            with self.assertRaisesRegex(RuntimeError, 'UNAVAILABLE'): target.snapshot()
            target.api.hidden.clear(); target.api.windows[30] = target.api.windows.pop(20)
            target.api.pids[30] = 100; target.api.owners[30] = 10
            with self.assertRaisesRegex(RuntimeError, 'REPLACED'): target.snapshot()
            target = window(); target.snapshot()
            target.api.windows[11] = target.api.windows.pop(10); target.api.pids[11] = 100
            with self.assertRaisesRegex(RuntimeError, 'REPLACED'): target.snapshot()

    def test_unavailable_named_source_never_uses_screen_fallback(self):
        with patch.object(desktop, 'DesktopGrabber', side_effect=RuntimeError('GG_DESKTOP_WINDOW_UNOWNED')), \
                patch('PIL.ImageGrab.grab') as screen:
            with self.assertRaisesRegex(RuntimeError, 'UNOWNED'):
                vision.capture(dict(op='frame', window_title=TITLE))
        screen.assert_not_called()

    def test_request_forwards_title_with_existing_deadline_and_ram_activity(self):
        def run(command, **options):
            request = json.loads(command[-2])
            self.assertEqual(request['window_title'], TITLE)
            self.assertEqual(options['timeout'], 8)
            self.assertGreater(options['max_output_bytes'], 0)
            return 0, b'{"ok":true,"result":{"frame_count":1}}', b'', 'NONE'
        with patch.object(activity, '_get_channel', return_value=activity._MemoryChannel()), \
                patch('backend.platform_process.run_bounded', side_effect=run):
            result = vision.request('frame', window_title=TITLE, timeout=100)
        self.assertEqual(result['frame_count'], 1)

    def test_default_constructor_and_validation_are_unchanged(self):
        self.assertNotIn('window_title', vision.validate(dict(op='frame')))
        source = Source()
        with patch.object(desktop, 'DesktopGrabber', return_value=source) as ctor:
            vision.capture(dict(op='frame'))
        ctor.assert_called_once_with()

    def test_metadata_carries_the_selected_window_coordinate_selector(self):
        target = desktop.DesktopGrabber.__new__(desktop.DesktopGrabber)
        target._check = lambda: None
        target._size = (320, 200); target._geometry = (100, 100)
        target._window = window()
        target._window.title = TITLE; target._window.handle = 20
        target._window._anchor = (10, 100, 12.5, desktop.WINDOW_TITLE)
        target._window.baseline = (20, 100, 12.5, 144, (100, 100, 420, 300))
        result = target.metadata([3, 6, 100, 80])
        self.assertEqual(result['window_role'], 'dialog')
        self.assertEqual(result['image_to_window']['window_title'], TITLE)
        self.assertEqual(result['image_to_window']['scale'], [2/3, 2/3])
        self.assertEqual(result['image_to_window']['offset'], [2, 4])

    def test_cli_and_mcp_expose_only_named_window_selection(self):
        import os
        project = next(p for p in Path(__file__).resolve().parents if (p / 'backend').is_dir())
        candidate = Path(os.environ.get('GG_DIALOG_EYES_CLI', project / 'gg-eyes'))
        scope = runpy.run_path(str(candidate), run_name='owned_dialog_eyes_module')
        for tool in scope['TOOLS']:
            if tool['name'] in {'frame', 'clip'}:
                props = tool['inputSchema']['properties']
                self.assertIn('window_title', props)
                self.assertNotIn('hwnd', props); self.assertNotIn('pid', props)
        calls = []
        scope['main'].__globals__['perform'] = lambda name, args: calls.append((name, args)) or []
        with patch('sys.argv', [str(candidate), 'frame', '--window-title', TITLE]):
            self.assertEqual(scope['main'](), 0)
        self.assertEqual(calls[0][1]['window_title'], TITLE)

