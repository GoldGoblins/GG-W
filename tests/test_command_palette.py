"""Actual palette search and Main's existing dispatch, with owned offline peers."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

PROJECT = Path(__file__).resolve().parents[1]


def read_qml(path):
    return path.read_text(encoding="utf-8")


def main_function(source, name):
    match = re.search(r"(?m)^    function " + re.escape(name) + r"\(", source)
    if not match:
        raise AssertionError("Missing production function " + name)
    position = source.index("{", match.end())
    depth = 1
    cursor = position + 1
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


class CommandPaletteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from backend.test_artifact_budget import ArtifactBudget
        cls.contexts = ExitStack()
        cls.addClassCleanup(cls.contexts.close)
        temporary = cls.contexts.enter_context(tempfile.TemporaryDirectory(prefix="gg-command-palette-"))
        cls.budget = cls.contexts.enter_context(ArtifactBudget(Path(temporary)))
        cls.contexts.enter_context(patch.dict(os.environ, {
            "QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software",
            "QT_QUICK_CONTROLS_STYLE": "Basic", "QML_DISABLE_DISK_CACHE": "1",
            "TEMP": str(cls.budget.path), "TMP": str(cls.budget.path),
        }))
        from PySide6.QtGui import QFont, QFontDatabase, QGuiApplication
        cls.app = QGuiApplication.instance() or QGuiApplication([])
        if os.name == "nt":
            fonts = Path(os.environ.get("SystemRoot", "C:/Windows")) / "Fonts"
            QFontDatabase.addApplicationFont(str(fonts / "consola.ttf"))
            QFont.insertSubstitution("monospace", "Consolas")

    def setUp(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtQml import QQmlComponent, QQmlEngine
        from PySide6.QtQuick import QQuickWindow
        from backend import workbench_registry
        self.engine = QQmlEngine()
        self.warnings = []
        self.engine.warnings.connect(lambda rows: self.warnings.extend(row.toString() for row in rows))
        main = read_qml(PROJECT / "qml/Main.qml")
        workspace_source = read_qml(PROJECT / "qml/components/WorkspaceSurface.qml")
        availability = re.search(
            r"(?m)^    readonly property bool codeSaveAvailable:\n((?:        .*\n)+)", workspace_source)
        self.assertIsNotNone(availability)
        availability = availability.group(1).strip().replace("root.", "peer.")
        save_functions = "\n".join(main_function(workspace_source, name).replace("root.", "peer.")
                                   for name in ("saveCodeBuffer", "saveVaultBuffer"))
        functions = "\n".join(main_function(main, name) for name in (
            "settingsContainsItem", "floatingFocusCandidate", "restoreFloatingFocus",
            "openWallet", "closeWallet", "closeCommandPalette",
            "refreshToolAdapterCatalog", "acceptToolAdapterCatalog", "toolReferenceRows",
            "commandPaletteRows", "quickOpenRows", "commandPaletteItems", "executeCommand",
            "openCommandPalette", "openQuickOpen", "openSettingsPage"))
        # This fixture covers ordinary commands. Package-specific fixtures
        # inject the actual function and must never receive a duplicate peer.
        if not re.search(r"\bfunction\s+packageCommandRows\s*\(", functions):
            functions += "\n    function packageCommandRows(){return []}\n"
        fixture = '''import QtQuick
import QtQuick.Controls
ApplicationWindow {
    id:root; width:1000; height:760; visible:true
    property var commandPalette:null
    property bool commandPaletteOpen:false
    property var commandPalettePreviousFocus:null
    property var walletPreviousFocus:null
    property string commandPaletteMode:'COMMAND'
    property var toolAdapterCatalogData:({operations:[]})
    property int toolAdapterCatalogGeneration:0
    property var contributions:[]
    property var actions:[]
    property bool settingsOpen:false
    property bool walletOpen:false
    property real walletX:-1
    property real walletY:-1
    property string engineTarget:'GPT_TUI'
    property bool visualLayoutLocked:true
    property string visualSelectedSurface:''
    property string chatSessionsJson:'[]'
    property int persisted:0
    property var workspace:peer
    property var surfaceHost:host
    QtObject {id:settingsPopup;property string page:'';property string searchText:''}
    QtObject {id:walletPopup}
    Item {id:composer}
    QtObject {
        id:host
        property int saveWrites:0
        property bool saveFails:false
        function toolAdapterCatalog(){return JSON.stringify({
            schema:'gg.workbench.tool-catalog-request.v1',generation:1,state:'PENDING'})}
        function activateGptTui(value){root.record('resume-gpt')}
        function resumeGrokTui(value){root.record('resume-grok')}
        function dataVaultSave(branch,path,revision,text){
            saveWrites+=1
            return JSON.stringify(saveFails ? {error:'Owned save failure'} : {editable:true,text:text})
        }
    }
    QtObject {id:codeEditor;property string text:'Owned text'}
    QtObject {
        id:peer
        property bool codeAuthoringActive:true
        property string currentObjectType:'CODE_FILE'
        property string currentObjectProvenance:'REAL_UI_STATE'
        readonly property bool codeSaveAvailable:AVAILABILITY
        property var vaultDocument:null
        property var vaultFiles:({'owned':{branch:'owned',path:'owned.txt'}})
        property string currentObjectId:'owned'
        property string editorBaseText:''
        property bool editorDirty:true
        property string editorFeedbackState:''
        property string liveAidEvidenceSummary:''
        property bool liveFeedbackEnabled:false
        property string hostKind:'CODE'
        property var objects:[{id:'quick.object.owned',label:'Owned note',description:'Owned buffer'}]
        function quickOpenRows(){return objects.slice()}
        function runCodeCheck(){root.record('check')}
        function scratchHost(){return host}
        function saveScratchBuffer(){root.record('save');return true}
        function scheduleLiveAidAnalysis(){root.record('analysis')}
        function setHostKind(value){hostKind=value;root.record('view.'+value)}
        function focusObject(value){root.record('object.'+value)}
        function forceActiveFocus(){root.record('focus-workspace')}
SAVE_FUNCTIONS
    }
    function record(value){actions=actions.concat([value])}
    function workbenchExtensionRows(){return contributions}
    function workbenchHostEnabled(kind){return contributions.some(function(row){return row.hostKind===kind&&row.enabled!==false})}
    function openSettings(){settingsOpen=true;record('settings')}
    function raiseFloatingPanel(panel){}
    function pullCryptoStatus(){}
    function setVisualLock(value){visualLayoutLocked=value;record('layout')}
    function resetVisualStandard(){record('reset-layout')}
    function openVisualSource(value){record('source')}
    function toggleAppFullscreen(){record('fullscreen')}
    function requestShellReload(){record('reload')}
    function persistDesktopSettings(){persisted+=1}
    function resumeChatSessionFromPalette(value){record('resume')}
FUNCTIONS
}'''.replace("SAVE_FUNCTIONS", save_functions).replace("AVAILABILITY", availability).replace("FUNCTIONS", functions)
        self.component = QQmlComponent(self.engine)
        self.component.setData(fixture.encode(), QUrl())
        self.assertTrue(self.component.isReady(), [row.toString() for row in self.component.errors()])
        self.window = self.component.create()
        self.assertIsNotNone(self.window)
        self.window.setProperty("contributions", workbench_registry.rows(workbench_registry.default_state()))
        path = PROJECT / "qml/components/CommandPalette.qml"
        self.palette_component = QQmlComponent(self.engine)
        self.palette_component.setData(read_qml(path).encode(), QUrl.fromLocalFile(str(path)))
        self.assertTrue(self.palette_component.isReady(), [row.toString() for row in self.palette_component.errors()])
        self.palette = self.palette_component.createWithInitialProperties({"parent": self.window.contentItem()})
        self.assertIsNotNone(self.palette)
        self.window.setProperty("commandPalette", self.palette)
        self.emitted = []
        self.palette.commandRequested.connect(self.emitted.append)
        self.palette.commandRequested.connect(lambda identity: self.js("executeCommand(" + json.dumps(identity) + ")"))
        self.js("commandPalette.width=width;commandPalette.height=height;"
                "commandPalette.commands=Qt.binding(function(){return root.commandPaletteItems()});"
                "commandPalette.visible=Qt.binding(function(){return root.commandPaletteOpen})")
        self.js("openCommandPalette()")
        self.wait()

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        self.app.processEvents()
        self.engine.deleteLater()
        self.app.processEvents()
        self.budget.check_budget()

    @staticmethod
    def wait():
        from PySide6.QtTest import QTest
        QTest.qWait(40)

    def js(self, expression, item=None):
        from PySide6.QtQml import QQmlExpression, qmlContext
        item = item or self.window
        call = QQmlExpression(qmlContext(item), item, expression)
        value = call.evaluate()
        self.assertFalse(call.hasError(), call.error().toString())
        if isinstance(value, tuple):
            value = value[0]
        return value.toVariant() if hasattr(value, "toVariant") else value

    def query(self, value):
        from PySide6.QtQuick import QQuickItem
        field = self.palette.findChild(QQuickItem, "commandPaletteField")
        field.setProperty("text", value)
        self.app.processEvents()
        return self.js("filteredCommands()", self.palette)

    def test_swedish_synonyms_accents_and_word_order_do_not_execute(self):
        for query, wanted in (
            ("jag vill öppna inställningar", "workbench.openSettings"),
            ("OPPNA INSTALLNINGAR", "workbench.openSettings"),
            ("open settings", "workbench.openSettings"),
            ("kod spara", "code.saveBuffer"),
            ("öppna kommandotolk", "workspace.TERMINAL"),
            ("byt chattmotor codex", "engine.GPT_TUI"),
            ("kontrollera syntax", "code.runCheck"),
        ):
            with self.subTest(query=query):
                self.assertIn(wanted, [row["id"] for row in self.query(query)])
        self.assertEqual(self.js("actions"), [])
        self.assertEqual(self.window.property("persisted"), 0)
        self.assertFalse(self.warnings, self.warnings)

    def test_registered_parameters_examples_and_effects_use_existing_text(self):
        from PySide6.QtQuick import QQuickItem
        rows = {row["id"]: row for row in self.js("commandPaletteRows()")}
        page = rows["settings.APPEARANCE"]
        self.assertEqual(page["parameters"], [{"name": "sida", "value": "APPEARANCE"}])
        self.assertIn("F1", page["example"])
        self.assertNotEqual(rows["code.runCheck"]["access"], rows["code.saveBuffer"]["access"])
        self.assertEqual(rows["code.saveBuffer"]["access"], "Lokal ändring")
        self.assertIn("kontrolleras", rows["engine.GPT_TUI"]["installationStatus"].lower())
        self.assertTrue(rows["workspace.CODE"]["origin"].startswith("gg.surface."))
        self.assertTrue(all(row["registered"] and "action_authority" not in row for row in rows.values()))
        self.window.setProperty("chatSessionsJson", json.dumps([{
            "session_id": "owned-private-binding", "engine": "GPT_TUI", "title": "Own test chat"}]))
        session = next(row for row in self.js("commandPaletteRows()") if row["access"] == "Sessionsbyte")
        self.assertNotIn("owned-private-binding", session["description"])
        self.assertEqual(session["parameters"], [{"name": "chatt", "value": "Own test chat"}])
        self.query("utseende")
        text = [item.property("text") for item in self.palette.findChildren(QQuickItem)]
        self.assertTrue(any(isinstance(value, str) and "Parametrar:" in value and "Exempel:" in value for value in text))
        self.assertFalse(self.warnings, self.warnings)

    def test_real_keyboard_routes_only_the_selected_registered_command(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        self.query("oppna installningar")
        QTest.keyClick(self.window, Qt.Key_Return)
        self.assertEqual(self.emitted, ["workbench.openSettings"])
        self.assertEqual(self.js("actions"), ["settings"])
        self.assertTrue(self.window.property("settingsOpen"))
        self.assertFalse(self.window.property("commandPaletteOpen"))
        self.assertFalse(self.warnings, self.warnings)

    def test_invalid_parameters_and_unavailable_write_have_no_effect(self):
        for identity, parameter in (("settings.INVALID", "sida"), ("engine.INVALID", "motor")):
            self.assertIs(self.js("executeCommand(" + json.dumps(identity) + ")"), False)
            self.assertIn(parameter, self.palette.property("statusMessage"))
        self.js("workspace.vaultDocument={editable:false,text:'Owned read-only text'}")
        save_row = next(row for row in self.js("commandPaletteRows()") if row["id"] == "code.saveBuffer")
        self.assertFalse(save_row["available"], "A read-only vault document was offered as writable")
        self.assertIs(self.js("executeCommand('code.saveBuffer')"), False)
        self.assertIn("skrivskyddat", self.palette.property("statusMessage"))
        self.assertEqual(self.js("actions"), [])
        self.assertEqual(self.window.property("persisted"), 0)
        self.assertTrue(self.window.property("commandPaletteOpen"))
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        self.query("spara kod")
        QTest.keyClick(self.window, Qt.Key_Return)
        self.assertEqual(self.emitted, [], "Unavailable saving reached the dispatcher")
        self.assertEqual(self.js("surfaceHost.saveWrites"), 0)
        # An already-rendered writable offer must not survive a read-only flip.
        self.js("workspace.vaultDocument={editable:true,revision:'owned-revision',text:'Owned text'}")
        old_rows = self.js("commandPaletteRows()")
        self.assertTrue(next(row for row in old_rows if row["id"] == "code.saveBuffer")["available"])
        self.js("workspace.vaultDocument={editable:false,text:'Owned read-only text'}")
        self.palette.setProperty("commands", old_rows)
        self.query("spara kod")
        QTest.keyClick(self.window, Qt.Key_Return)
        self.assertEqual(self.emitted, ["code.saveBuffer"])
        self.assertEqual(self.js("surfaceHost.saveWrites"), 0, "A stale offer reached the write callback")
        self.assertIn("skrivskyddat", self.palette.property("statusMessage"))
        # The real saveCodeBuffer/saveVaultBuffer chain can also fail after validation.
        self.js("workspace.vaultDocument={editable:true,revision:'owned-revision',text:'Owned text'};"
                "surfaceHost.saveFails=true;"
                "commandPalette.commands=Qt.binding(function(){return root.commandPaletteItems()})")
        self.query("spara kod")
        QTest.keyClick(self.window, Qt.Key_Return)
        self.assertEqual(self.js("surfaceHost.saveWrites"), 1)
        self.assertTrue(self.window.property("commandPaletteOpen"))
        self.assertEqual(self.palette.property("query"), "spara kod")
        self.assertIn("Owned save failure", self.palette.property("statusMessage"))
        self.assertEqual(self.js("actions"), [])
        self.js("workspace.vaultDocument={editable:false,text:'Owned read-only text'}")
        self.query("kontrollera syntax")
        QTest.keyClick(self.window, Qt.Key_Return)
        self.assertEqual(self.emitted, ["code.saveBuffer", "code.saveBuffer", "code.runCheck"])
        self.assertEqual(self.js("actions"), ["check"], "Local checking must remain available")
        self.assertEqual(self.window.property("persisted"), 0)
        self.assertFalse(self.warnings, self.warnings)

    def test_stale_workspace_and_quick_open_results_are_resolved_again(self):
        self.query("kommandotolk")
        old_rows = self.palette.property("commands")
        self.js("contributions=contributions.map(function(row){var copy=Object.assign({},row);"
                "if(copy.hostKind==='TERMINAL')copy.enabled=false;return copy})")
        self.palette.setProperty("commands", old_rows)
        self.assertIs(self.js("executeCommand('workspace.TERMINAL')"), False)
        self.assertIn("inte längre aktiverad", self.palette.property("statusMessage"))
        self.js("openQuickOpen()")
        old_rows = self.js("quickOpenRows()")
        self.js("workspace.objects=[]")
        self.palette.setProperty("commands", old_rows)
        self.assertIs(self.js("executeCommand('quick.object.owned')"), False)
        self.assertEqual(self.js("actions"), [])
        self.assertFalse(self.warnings, self.warnings)


if __name__ == "__main__":
    unittest.main()
