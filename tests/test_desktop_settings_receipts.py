"""Production Main hydration/persistence handlers with offline Qt and owned files."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

PROJECT = next(parent for parent in Path(__file__).resolve().parents
               if (parent / "backend/desktop_settings.py").is_file())
MAIN_SOURCE = Path(os.environ.get("GG_SETTINGS_TEST_MAIN", PROJECT / "qml/Main.qml"))
SCRATCH = Path(os.environ["GG_SETTINGS_TEST_SCRATCH"]) if "GG_SETTINGS_TEST_SCRATCH" in os.environ else None


def main_block(source, name, function=True):
    prefix = "function " + name + "(" if function else name + ":"
    match = re.search(r"(?m)^    " + re.escape(prefix), source)
    assert match, name
    position = source.index("{", match.end())
    depth, cursor = 1, position + 1
    while depth:
        char = source[cursor]
        if char in "\"'":
            quote = char
            cursor += 1
            while source[cursor] != quote:
                cursor += 2 if source[cursor] == "\\" else 1
        elif source.startswith("//", cursor):
            cursor = source.index("\n", cursor)
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
        cursor += 1
    return source[match.start():cursor]


class SettingsReceiptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        global SCRATCH
        from contextlib import ExitStack
        from backend.test_artifact_budget import ArtifactBudget
        cls.contexts = ExitStack()
        cls.addClassCleanup(cls.contexts.close)
        if SCRATCH is None:
            outer = cls.contexts.enter_context(tempfile.TemporaryDirectory(prefix="gg-settings-receipts-"))
            budget = cls.contexts.enter_context(ArtifactBudget(Path(outer)))
            SCRATCH = budget.path
        cls.contexts.enter_context(patch.dict(os.environ, {
            "QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software",
            "QT_QUICK_CONTROLS_STYLE": "Basic", "QML_DISABLE_DISK_CACHE": "1",
            "TEMP": str(SCRATCH), "TMP": str(SCRATCH)}))
        from PySide6.QtGui import QGuiApplication
        cls.app = QGuiApplication.instance() or QGuiApplication([])

    def setUp(self):
        from backend import desktop_settings
        self.settings = desktop_settings
        self.path = SCRATCH / (self._testMethodName + ".json")
        self.addCleanup(self.path.unlink, missing_ok=True)
        self.addCleanup(patch.stopall)
        patch.object(desktop_settings, "SETTINGS_PATH", self.path).start()

    def fixture(self, *, attach=True, readonly_radius=False):
        from PySide6.QtCore import QObject, Slot, QUrl
        from PySide6.QtQml import QQmlComponent, QQmlEngine
        settings, path = self.settings, self.path
        class Host(QObject):
            def __init__(self, parent=None):
                super().__init__(parent)
                self.saves = []
                self.root = None
                self.visual = {}
            def set_qml_root(self, root):
                self.root = root
            @Slot(str, result=str)
            def saveDesktopSettings(self, raw):
                self.saves.append(json.loads(raw))
                return settings.save_settings(self.saves[-1], path)
            @Slot(str, result=str)
            def saveDesktopSettingsWithStatus(self, raw):
                self.saves.append(json.loads(raw))
                return json.dumps(settings.save_settings_with_receipt(self.root, self.saves[-1]))
            @Slot(result=str)
            def desktopSettingsStatus(self):
                return json.dumps(settings.refresh_settings_receipt(self.root))
            @Slot(result=str)
            def loadVisualLayoutState(self):
                return json.dumps(self.visual)
            @Slot(str, result=str)
            def desktopBackgroundSource(self, raw):
                value = settings.background_image_source(raw)
                return json.dumps({'source': value, 'ok': not raw.strip() or bool(value)})
        self.host = Host()
        self.engine = QQmlEngine()
        self.component = QQmlComponent(self.engine)
        self.addCleanup(self.engine.deleteLater)
        source = MAIN_SOURCE.read_text(encoding="utf-8")
        names = ["chooseBackgroundImage", "persistDesktopSettings", "colorHex", "visualThemeObject", "applyVisualThemeTokens",
                 "commitVisualState", "loadVisualLayoutState"]
        if "function acceptDesktopSettingsReceipt(" in source:
            names.append("acceptDesktopSettingsReceipt")
        functions = "\n".join(main_block(source, name) for name in names)
        handler = main_block(source, "onDesktopShellChanged", False)
        handler += "\n" + main_block(source, "onSurfaceHostChanged", False)
        qml = '''import QtQuick
import "''' + QUrl.fromLocalFile(str(PROJECT / "qml/components")).toString() + '''" as RuntimeTheme
Item {
    id: root
    property var surfaceHost: null
    property bool desktopSettingsHydrating: false
    property string desktopSettingsStatus: ""
    property string desktopSettingsDetail: ""
    property string desktopSettingsReceiptJson: "{}"
    property string engineTarget: "GROK_TUI"
    property bool reducedMotion: false
    property real alphaChatWidthRatio: 0.31
    property int alphaTelemetryWidth: 168
    property int alphaUtilityHeight: 112
    property color cyan: "#87afd7"
    property var paletteRoles: ({})
    property color frameBorder: "#6a6a6a"
    property int frameRadius: 4
    property bool showOpenTabInInput: false
    property bool showInnerEditorChrome: true
    property bool showProductSourceTabs: false
    property bool alphaShowDemoFixtures: false
    property bool desktopShell: false
    property var workspaceFolders: []
    property bool workspaceTrusted: true
    property var dataVaultFolders: []
    property string backgroundImage: ""
    property string backgroundImageError: ""
    property var visualLayoutData: ({})
    property string visualThemeId: "obsidian-ledger"
    property string visualProfileId: "standard"
    property int visualLayoutRevision: 0
    property bool visualStateReady: false
    property string visualEditorMode: "NORMAL"
    property string visualSelectedSurface: ""
    property color canvas: "#111111"
    property color surface: "#151515"
    function applyDesktopShellNow() {}
    function pullCryptoStatus() {}
    function loadWorkbenchExtensions() {}
    function applyVisualProfile() {}
    function scheduleVisualLayoutSave() {}
    function openVisualSource(source) {}
''' + functions + "\n" + handler + "\n}"
        if readonly_radius:
            qml = qml.replace("property int frameRadius: 4", "readonly property int frameRadius: 4")
        self.component.setData(qml.encode(), QUrl.fromLocalFile(str(SCRATCH / "MainFixture.qml")))
        deadline = time.monotonic() + 3
        while self.component.isLoading() and time.monotonic() < deadline:
            self.app.processEvents()
        self.assertTrue(self.component.isReady(), [error.toString() for error in self.component.errors()])
        root = self.component.create()
        self.assertIsNotNone(root)
        self.addCleanup(root.deleteLater)
        self.host.root = root
        self.Host = Host
        if attach:
            root.setProperty("surfaceHost", self.host)
        return root

    def test_real_main_hydration_does_not_save_incomplete_folder_lists(self):
        payload = {"engineTarget": "GPT_TUI", "desktopShell": True,
                   "workspaceFolders": ["/owned/settings007"],
                   "dataVaultFolders": [str(SCRATCH / "owned-vault")]}
        self.settings.save_settings(payload, self.path)
        before = self.path.read_bytes()
        root = self.fixture()
        self.settings.apply_to_root(root)
        self.assertEqual(self.path.read_bytes(), before, "production handler saved an incomplete hydration snapshot")
        self.assertEqual(self.host.saves, [])

    def test_actual_main_background_normalizes_before_apply_and_preserves_choice_on_invalid_source(self):
        from PySide6.QtQml import QQmlExpression, qmlContext
        root = self.fixture()
        def choose(raw):
            expression = QQmlExpression(qmlContext(root), root, 'chooseBackgroundImage('+json.dumps(raw)+')')
            result = expression.evaluate()
            self.assertFalse(expression.hasError(), expression.error().toString())
            return result[0] if isinstance(result, tuple) else result
        chosen = SCRATCH / 'chosen background #1.png'
        self.assertTrue(choose(str(chosen)))
        self.assertEqual(root.property('backgroundImage'), chosen.as_uri())
        self.assertEqual(self.settings.load_settings(self.path)['backgroundImage'], chosen.as_uri())
        before = self.path.read_bytes()
        saves = len(self.host.saves)
        self.assertFalse(choose('https://example.invalid/no-fetch.png'))
        self.assertEqual(root.property('backgroundImage'), chosen.as_uri())
        self.assertTrue(root.property('backgroundImageError'))
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(len(self.host.saves), saves)
        self.assertTrue(choose(''))
        self.assertEqual(root.property('backgroundImage'), '')
        self.assertEqual(root.property('backgroundImageError'), '')
        self.assertEqual(self.settings.load_settings(self.path)['backgroundImage'], '')

    def test_real_resident_constructor_guards_host_connection_and_next_event_turn(self):
        from backend import resident_chat_qt
        payload = {"desktopShell": True, "workspaceFolders": ["/owned/resident"],
                   "dataVaultFolders": [str(SCRATCH / "resident-vault")]}
        self.settings.save_settings(payload)
        before = self.path.read_bytes()
        root = self.fixture(attach=False)
        patch.object(resident_chat_qt, "ChatSurfaceHost", self.Host).start()
        transport = resident_chat_qt.ResidentChatTransport(root, root, lambda *args: None)
        self.addCleanup(transport.deleteLater)
        host = root.property("surfaceHost")
        self.assertTrue(root.property("desktopSettingsHydrating"))
        self.app.processEvents()
        self.assertFalse(root.property("desktopSettingsHydrating"))
        self.assertEqual(host.saves, [])
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.receipt(root)["property_readback"], "MATCH")

    def receipt(self, root):
        return json.loads(root.property("desktopSettingsReceiptJson"))

    def test_default_missing_load_is_not_reported_saved(self):
        root = self.fixture()
        receipt = self.settings.apply_to_root(root)
        self.assertEqual(receipt["source"], "DEFAULT_MISSING")
        self.assertEqual(receipt["persistence"], "NOT_ATTEMPTED")
        self.assertEqual(receipt["property_readback"], "MATCH")
        self.assertTrue(all(row["source"] == "DEFAULT" for row in receipt["fields"]))
        self.assertFalse(self.path.exists())

    def test_invalid_and_unreadable_document_defaults_have_different_sources(self):
        self.path.write_text("{invalid", encoding="utf-8")
        data, provenance = self.settings.load_settings_report()
        self.assertEqual(data, self.settings.normalize_settings({}))
        self.assertEqual(provenance["source"], "DEFAULT_INVALID")
        self.assertEqual(self.path.read_text(), "{invalid")
        self.path.unlink()
        self.path.mkdir()
        try:
            self.assertEqual(self.settings.load_settings_report()[1]["source"], "DEFAULT_UNREADABLE")
        finally:
            self.path.rmdir()

    def test_normalization_and_actual_saved_readback_then_fresh_process(self):
        root = self.fixture()
        payload = {"engineTarget": "GPT_TUI", "chatWidthRatio": 99,
                   "accentColor": "#FF112233", "frameRadius": -10}
        applied = self.settings.apply_to_root(root, payload)
        self.assertEqual(applied["property_readback"], "MATCH")
        result = self.settings.save_settings_with_receipt(root, payload)
        self.assertEqual(result["persistence"], "SAVED")
        fields = {row["key"]: row for row in result["fields"]}
        self.assertEqual(fields["chatWidthRatio"]["source"], "NORMALIZED")
        self.assertEqual(fields["accentColor"]["source"], "NORMALIZED")
        self.assertEqual(fields["frameRadius"]["source"], "NORMALIZED")
        self.assertNotIn("READY", json.dumps(result))
        overlay = str(Path(self.settings.__file__).parent)
        fresh_state = SCRATCH / "fresh-state"
        fresh_state.mkdir()
        (fresh_state / "settings-v1.json").write_bytes(self.path.read_bytes())
        script = '''import json,sys
from pathlib import Path
import backend
backend.__path__=[sys.argv[1],*backend.__path__]
from backend.desktop_settings import load_settings_report
data,receipt=load_settings_report()
assert data['engineTarget']=='GPT_TUI' and data['chatWidthRatio']==0.5
assert data['accentColor']=='#112233' and data['frameRadius']==0
assert receipt['source']=='SAVED' and set(receipt['fields'].values())=={'SAVED'}
print('FRESH_PROCESS_SAVED_READBACK=PASS')
'''
        process = subprocess.run([sys.executable, "-X", "utf8", "-B", "-c", script, overlay],
                                 cwd=PROJECT, env={**os.environ, "GG_DESKTOP_STATE_ROOT": str(fresh_state)},
                                 capture_output=True, text=True, timeout=15)
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertEqual(process.stdout.strip(), "FRESH_PROCESS_SAVED_READBACK=PASS")

    def profile(self, root, tokens):
        self.host.visual = {"activeTheme": "owned", "activeProfile": "standard",
                            "themes": {"owned": {"tokens": tokens, "profiles": {}}}}
        root.loadVisualLayoutState()

    def test_actual_main_visual_override_detected_even_when_equal_to_saved(self):
        root = self.fixture()
        self.settings.save_settings({"accentColor": "#87afd7", "frameRadius": 4})
        self.settings.apply_to_root(root)
        self.profile(root, {"accent": "#87afd7", "frameRadius": 4})
        receipt = self.settings.refresh_settings_receipt(root)
        fields = {row["key"]: row for row in receipt["fields"]}
        self.assertEqual(fields["accentColor"]["owner"], "VISUAL_PROFILE")
        self.assertEqual(fields["accentColor"]["state"], "MATCH")
        self.assertEqual(fields["frameRadius"]["owner"], "VISUAL_PROFILE")
        self.assertEqual(receipt["label"], "INLÄST · PROFIL")

    def test_actual_main_visual_override_difference_is_explicit(self):
        root = self.fixture()
        self.settings.save_settings({"accentColor": "#87afd7", "frameRadius": 4})
        self.settings.apply_to_root(root)
        self.profile(root, {"accent": "#112233", "frameRadius": 6})
        receipt = self.settings.refresh_settings_receipt(root)
        fields = {row["key"]: row for row in receipt["fields"]}
        self.assertEqual(fields["accentColor"]["state"], "PROFILE_OVERRIDE")
        self.assertEqual(fields["frameRadius"]["state"], "PROFILE_OVERRIDE")
        self.assertEqual(receipt["property_readback"], "PROFILE_OVERRIDE")

    def test_stale_profile_metadata_does_not_claim_actual_override(self):
        root = self.fixture()
        self.settings.save_settings({"accentColor": "#87afd7"})
        self.settings.apply_to_root(root)
        self.profile(root, {"accent": "#112233"})
        root.setProperty("cyan", "#445566")
        receipt = self.settings.refresh_settings_receipt(root)
        row = next(row for row in receipt["fields"] if row["key"] == "accentColor")
        self.assertEqual((row["owner"], row["state"]), ("DESKTOP_SETTINGS", "DIFFERENT"))

    def test_real_qt_readonly_setter_false_is_failure_even_if_readback_matches(self):
        root = self.fixture(readonly_radius=True)
        receipt = self.settings.apply_to_root(root, {"frameRadius": 4})
        row = next(row for row in receipt["fields"] if row["key"] == "frameRadius")
        self.assertEqual(row["state"], "SET_FAILED")
        self.assertEqual(receipt["property_readback"], "PARTIAL")
        self.assertFalse(root.property("desktopSettingsHydrating"))

    def test_setter_success_with_different_readback_is_reported(self):
        root = self.fixture(readonly_radius=True)
        actual_setter = root.setProperty
        def setter(prop, value):
            if prop == "frameRadius":
                return True
            return actual_setter(prop, value)
        class Root:
            setProperty = staticmethod(setter)
            property = staticmethod(root.property)
        receipt = self.settings.apply_to_root(Root(), {"frameRadius": 7})
        row = next(row for row in receipt["fields"] if row["key"] == "frameRadius")
        self.assertEqual(row["state"], "DIFFERENT")

    def test_getter_and_setter_failures_have_only_bounded_codes(self):
        root = self.fixture()
        actual_setter = root.setProperty
        actual_getter = root.property
        class Root:
            def setProperty(self, prop, value):
                if prop == "frameRadius":
                    raise RuntimeError("PRIVATE_VALUE_SHOULD_NOT_ESCAPE")
                return actual_setter(prop, value)
            def property(self, prop):
                if prop == "engineTarget":
                    raise RuntimeError("PRIVATE_VALUE_SHOULD_NOT_ESCAPE")
                return actual_getter(prop)
        receipt = self.settings.apply_to_root(Root(), {})
        fields = {row["key"]: row for row in receipt["fields"]}
        self.assertEqual(fields["frameRadius"]["state"], "SET_FAILED")
        self.assertEqual(fields["engineTarget"]["state"], "READ_FAILED")
        self.assertNotIn("PRIVATE_VALUE", json.dumps(receipt))
        self.assertFalse(root.property("desktopSettingsHydrating"))

    def test_real_windows_replace_failure_preserves_previous_document_and_retries(self):
        if os.name != "nt":
            self.skipTest("Real Windows sharing violation fixture")
        import ctypes
        from ctypes import wintypes
        root = self.fixture()
        previous = {"engineTarget": "GPT_TUI", "dataVaultFolders": [str(SCRATCH / "old-vault")]}
        self.settings.save_settings(previous)
        before = self.path.read_bytes()
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                       wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        kernel.CreateFileW.restype = wintypes.HANDLE
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = kernel.CreateFileW(str(self.path), 0x80000000, 3, None, 3, 0x80, None)
        self.assertNotEqual(handle, wintypes.HANDLE(-1).value)
        try:
            result = self.settings.save_settings_with_receipt(root, {"engineTarget": "GROK_TUI"})
            self.assertEqual(result["persistence"], "FAILED")
            self.assertEqual(result["code"], "SAVE_FAILED")
            self.assertEqual(self.path.read_bytes(), before)
            self.assertEqual(result["label"], "SPARFEL")
        finally:
            kernel.CloseHandle(handle)
        result = self.settings.save_settings_with_receipt(root, {"engineTarget": "GROK_TUI"})
        self.assertEqual(result["persistence"], "SAVED")
        self.assertEqual(self.settings.load_settings()["engineTarget"], "GROK_TUI")

    def test_failure_after_publication_does_not_claim_saved_or_old_file(self):
        root = self.fixture()
        self.settings.save_settings({"engineTarget": "GPT_TUI"})
        with patch.object(self.settings, "sync_directory", side_effect=OSError("PRIVATE_VALUE")):
            result = self.settings.save_settings_with_receipt(root, {"engineTarget": "GROK_TUI"})
        self.assertEqual(result["persistence"], "FAILED")
        self.assertEqual(self.settings.load_settings()["engineTarget"], "GROK_TUI")
        self.assertNotIn("PRIVATE_VALUE", json.dumps(result))

    def test_returned_path_is_not_sufficient_without_real_saved_readback(self):
        root = self.fixture()
        self.settings.save_settings({"engineTarget": "GPT_TUI"})
        with patch.object(self.settings, "save_settings", return_value=str(self.path)):
            result = self.settings.save_settings_with_receipt(root, {"engineTarget": "GROK_TUI"})
        self.assertEqual(result["persistence"], "FAILED")
        self.assertEqual(result["code"], "READBACK_DIFFERENT")

    def test_actual_main_save_updates_existing_status_and_surfaces_failure(self):
        from PySide6.QtCore import QMetaObject
        root = self.fixture()
        self.settings.apply_to_root(root)
        QMetaObject.invokeMethod(root, "persistDesktopSettings")
        self.assertEqual(root.property("desktopSettingsStatus"), "SPARAT")
        self.assertEqual(self.receipt(root)["persistence"], "SAVED")
        before = self.path.read_bytes()
        with patch.object(self.settings, "atomic_replace", side_effect=OSError("PRIVATE_VALUE")):
            root.setProperty("alphaTelemetryWidth", 190)
            QMetaObject.invokeMethod(root, "persistDesktopSettings")
        self.assertEqual(root.property("desktopSettingsStatus"), "SPARFEL")
        self.assertEqual(self.path.read_bytes(), before)
        self.assertNotIn("PRIVATE_VALUE", root.property("desktopSettingsReceiptJson"))

    def test_visual_finish_failure_releases_hydration_guard_and_reports_bounded_error(self):
        root = self.fixture()
        queued = []
        self.settings.hydrate_to_root(root, lambda: None, queued.append)
        self.assertTrue(root.property("desktopSettingsHydrating"))
        actual_getter = root.property
        actual_setter = root.setProperty
        class Root:
            setProperty = staticmethod(actual_setter)
            property = staticmethod(actual_getter)
            def loadVisualLayoutState(self):
                raise RuntimeError("PRIVATE_VALUE_SHOULD_NOT_ESCAPE")
        self.settings.hydrate_to_root(Root(), lambda: None, queued.append)
        queued[-1]()
        self.assertFalse(root.property("desktopSettingsHydrating"))
        receipt = self.receipt(root)
        self.assertEqual(receipt["code"], "APPLY_FAILED")
        self.assertNotIn("PRIVATE_VALUE", json.dumps(receipt))

    def test_existing_normalize_load_save_cli_compatibility(self):
        from tests import test_desktop_settings
        self.assertEqual(test_desktop_settings.main(), 0)

    def test_normalization_reports_boolean_coercion_even_if_python_values_compare_equal(self):
        root = self.fixture()
        receipt = self.settings.save_settings_with_receipt(root, {"workspaceTrusted": 1})
        row = next(row for row in receipt["fields"] if row["key"] == "workspaceTrusted")
        self.assertEqual(row["source"], "NORMALIZED")
        self.assertTrue(self.settings.load_settings()["workspaceTrusted"])

    def test_dynamic_qobject_guard_remains_compatible_with_apply_to_root(self):
        from PySide6.QtCore import QObject
        root = QObject()
        # QObject.setProperty returns False when it successfully creates a
        # dynamic property. This internal guard must verify actual readback.
        receipt = self.settings.apply_to_root(root, {"engineTarget": "GPT_TUI"})
        self.assertEqual(root.property("engineTarget"), "GPT_TUI")
        self.assertFalse(root.property("desktopSettingsHydrating"))
        self.assertEqual(receipt["code"], "")

    def test_guard_failure_prevents_partly_applying_settings(self):
        root = self.fixture()
        actual_setter, actual_getter = root.setProperty, root.property
        attempted = []
        class Root:
            property = staticmethod(actual_getter)
            def setProperty(self, prop, value):
                if prop == "desktopSettingsHydrating":
                    return False
                attempted.append(prop)
                return actual_setter(prop, value)
        receipt = self.settings.apply_to_root(Root(), {"desktopShell": True})
        self.assertEqual(receipt["code"], "HYDRATION_GUARD_FAILED")
        self.assertEqual(attempted, [])
        self.assertEqual(self.host.saves, [])

    def test_actual_host_receipt_slot_rejects_invalid_payload_without_private_error(self):
        from backend.chat_surface_host import ChatSurfaceHost
        from types import SimpleNamespace
        root = self.fixture()
        host = SimpleNamespace(_qml_root=root)
        result = json.loads(ChatSurfaceHost.saveDesktopSettingsWithStatus(host, "{PRIVATE_VALUE"))
        self.assertEqual(result["code"], "INVALID_PAYLOAD")
        self.assertEqual(result["persistence"], "FAILED")
        self.assertFalse(self.path.exists())
        self.assertNotIn("PRIVATE_VALUE", json.dumps(result))
        result = json.loads(ChatSurfaceHost.saveDesktopSettingsWithStatus(host, '{"engineTarget":"GROK_TUI"}'))
        self.assertEqual(result["persistence"], "SAVED")
        self.assertEqual(result["property_readback"], "MATCH")
        status = json.loads(ChatSurfaceHost.desktopSettingsStatus(host))
        self.assertEqual(status["source"], "SAVED")

    def test_actual_settings_popup_renders_status_in_existing_footer(self):
        from PySide6.QtCore import QObject, QUrl
        from PySide6.QtQml import QQmlComponent, QQmlEngine
        engine = QQmlEngine()
        component = QQmlComponent(engine)
        source = MAIN_SOURCE.parent / "components/SettingsPopup.qml"
        text = source.read_text(encoding="utf-8")
        # The production popup is an Item inside Main's Window. Give its full
        # production body the same Window ownership, rather than creating a
        # standalone focus/tooltip tree with no QQuickWindow lifetime.
        prefix, body = text.split("FocusScope {", 1)
        wrapped = (prefix + 'Window {width:1100; height:760; visible:false\n'
                   + 'component CandidatePopup: FocusScope {' + body
                   + '\nItem {width:1100; height:760; CandidatePopup {objectName:"candidatePopup"; visible:false}}\n}')
        component.setData(wrapped.encode(), QUrl.fromLocalFile(str(PROJECT / "qml/components/SettingsPopup.qml")))
        deadline = time.monotonic() + 5
        while component.isLoading() and time.monotonic() < deadline:
            self.app.processEvents()
        self.assertTrue(component.isReady(), [error.toString() for error in component.errors()])
        window = component.create()
        self.assertIsNotNone(window, [error.toString() for error in component.errors()])
        root = window.findChild(QObject, "candidatePopup")
        self.assertIsNotNone(root)
        self.popup_objects = (engine, component, window, root)
        def cleanup():
            window.setVisible(False)
            window.deleteLater()
            engine.deleteLater()
            self.app.processEvents()
        self.addCleanup(cleanup)
        self.assertEqual(root.property("width"), 760)
        root.setProperty("settingsStatus", "SPARFEL")
        root.setProperty("settingsDetail", "Källa: sparad lokal fil. Fel: SAVE_FAILED.")
        status = root.findChild(QObject, "settingsPersistenceStatus")
        self.assertIsNotNone(status)
        self.assertEqual(status.property("text"), "SPARFEL")
        self.assertEqual(status.property("font").pixelSize(), 10)
        self.assertEqual(status.property("color").name(), "#6f7882")

