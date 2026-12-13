"""Headless native-focus ownership regressions; no Windows/Qt input APIs run."""
from __future__ import annotations

import ast
import ctypes
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock


PROJECT = Path(__file__).resolve().parents[1]


class WebViewBackgroundFocusTests(unittest.TestCase):
    def setUp(self):
        tree = ast.parse((PROJECT / "backend/windows_webview.py").read_text(encoding="utf-8"))
        helper = next(node for node in tree.body if isinstance(node, ast.FunctionDef)
                      and node.name == "_return_window_keyboard")
        view = next(node for node in tree.body if isinstance(node, ast.ClassDef)
                    and node.name == "WindowsFilteredWebView")
        isolated = ast.parse("class FocusView:\n    pass\n").body[0]
        isolated.body = [node for node in view.body if isinstance(node, ast.FunctionDef)
                         and node.name in {"_return_keyboard", "eventFilter"}]
        event_types = SimpleNamespace(MouseButtonPress=2, MouseButtonDblClick=4, TouchBegin=194)
        self.api = SimpleNamespace(GetFocus=Mock(return_value=202),
                                   GetForegroundWindow=Mock(return_value=101),
                                   IsChild=Mock(return_value=True), SetFocus=Mock())
        self.ctypes = SimpleNamespace(WinDLL=Mock(return_value=self.api),
                                      c_void_p=ctypes.c_void_p, c_int=ctypes.c_int)
        self.scope = {"_focus_api": self.api, "ctypes": self.ctypes,
                      "QEvent": SimpleNamespace(Type=event_types)}
        module = ast.fix_missing_locations(ast.Module(body=[helper, isolated], type_ignores=[]))
        exec(compile(module, "<actual webview focus methods>", "exec"), self.scope)
        self.window = SimpleNamespace(winId=Mock(return_value=101))
        self.restore_keyboard = self.scope["_return_window_keyboard"]

    def test_foreign_or_missing_foreground_never_changes_native_focus(self):
        for foreground in (303, None, 0):
            with self.subTest(foreground=foreground):
                self.api.GetForegroundWindow.return_value = foreground
                self.restore_keyboard(self.window)
        self.api.SetFocus.assert_not_called()
        self.api.GetFocus.assert_not_called()
        self.api.IsChild.assert_not_called()

    def test_foreground_main_returns_own_child_keyboard_focus(self):
        self.restore_keyboard(self.window)
        self.api.IsChild.assert_called_once_with(101, 202)
        self.api.SetFocus.assert_called_once_with(101)

    def test_no_main_or_unrelated_child_focus_does_not_change_focus(self):
        for focused, is_child in ((None, True), (0, True), (101, True), (303, False)):
            with self.subTest(focused=focused, is_child=is_child):
                self.api.GetFocus.return_value = focused
                self.api.IsChild.return_value = is_child
                self.restore_keyboard(self.window)
        self.api.SetFocus.assert_not_called()

    def test_foreground_change_during_child_check_prevents_focus_write(self):
        self.api.GetForegroundWindow.side_effect = (101, 303)
        self.restore_keyboard(self.window)
        self.api.IsChild.assert_called_once_with(101, 202)
        self.api.SetFocus.assert_not_called()

    def test_native_api_initialization_registers_foreground_read(self):
        self.scope["_focus_api"] = None
        self.api.GetForegroundWindow.return_value = None
        self.restore_keyboard(self.window)
        self.ctypes.WinDLL.assert_called_once_with("user32", use_last_error=True)
        self.assertEqual(self.api.GetForegroundWindow.argtypes, [])
        self.assertIs(self.api.GetForegroundWindow.restype, ctypes.c_void_p)
        self.api.SetFocus.assert_not_called()

    def test_synthetic_main_mouse_events_cannot_activate_background_main(self):
        view = self.scope["FocusView"]()
        view._focus_window = self.window
        view._closed, view._token = False, [1]
        self.api.GetForegroundWindow.return_value = 303
        for event_type in (2, 4, 194):
            with self.subTest(event_type=event_type):
                event = SimpleNamespace(type=Mock(return_value=event_type))
                self.assertIs(view.eventFilter(self.window, event), False)
        self.api.SetFocus.assert_not_called()
        self.assertEqual(self.api.GetForegroundWindow.call_count, 3)


if __name__ == "__main__":
    unittest.main()
