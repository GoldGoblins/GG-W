"""Passive COMMANDS references use current sources and cannot execute tools."""
from contextlib import ExitStack
import ast
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import re
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from backend.test_artifact_budget import ArtifactBudget
from tests.test_command_palette import main_function

PROJECT=Path(__file__).resolve().parents[1]

def source(kind):
    names={"main":"qml/Main.qml","host":"backend/chat_surface_host.py",
           "workspace":"qml/components/WorkspaceSurface.qml"}
    override=os.environ.get("GG_COMMAND_UI_TEST_"+kind.upper())
    return (Path(override) if override else PROJECT/names[kind]).read_text(encoding="utf-8")

def host_class():
    from PySide6.QtCore import QObject,Slot,Signal,Qt
    tree=ast.parse(source("host"))
    cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=="ChatSurfaceHost")
    wanted={"toolAdapterCatalog","_toolAdapterCatalogPrepared","toolCommandReference"}
    methods=[n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name in wanted]
    if {n.name for n in methods}!=wanted:
        raise AssertionError("Production reference slots missing")
    methods+=ast.parse("def _dataVaultFolders(self):\n    return []\n").body
    methods=ast.parse("toolAdapterCatalogChanged=Signal(str)\n").body+methods
    definition=ast.ClassDef(name="HostProbe",bases=[ast.Name(id="QObject",ctx=ast.Load())],
                            keywords=[],body=methods,decorator_list=[])
    reader=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=="_ToolAdapterCatalogReader")
    scope=dict(QObject=QObject,Slot=Slot,Signal=Signal,Qt=Qt,json=json,threading=threading)
    exec(compile(ast.fix_missing_locations(ast.Module(body=[reader,definition],type_ignores=[])),
                 "<production command reference slots>","exec"),scope)
    return scope["HostProbe"]

class ToolCommandReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtGui import QGuiApplication
        os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
        os.environ.setdefault("QT_QUICK_BACKEND","software")
        os.environ.setdefault("QT_QUICK_CONTROLS_STYLE","Basic")
        os.environ.setdefault("QML_DISABLE_DISK_CACHE","1")
        cls.app=QGuiApplication.instance() or QGuiApplication([])
        cls.Host=host_class()

    def setUp(self):
        from backend import data_vault,workbench_registry
        self.resources=ExitStack();self.addCleanup(self.resources.close)
        outer=self.resources.enter_context(tempfile.TemporaryDirectory(prefix="gg-command-reference-case-"))
        self.budget=self.resources.enter_context(ArtifactBudget(Path(outer)))
        self.registry=workbench_registry;self.vault=data_vault
        self.reference_path=self.budget.path/"tools/blender/gg_blender_mcp.py"
        self.reference_path.parent.mkdir(parents=True)
        # Real source, rewritten only inside our fixture to prove raw-byte hashes.
        raw=(PROJECT/"tools/blender/gg_blender_mcp.py").read_bytes().replace(b"\r\n",b"\n")
        prefix="# Owned Unicode before the definition: \U0001f34d\n".encode()
        self.reference_path.write_bytes(b"\xef\xbb\xbf"+(prefix+raw).replace(b"\n",b"\r\n"))
        from backend import application_paths
        self.resources.enter_context(patch.object(application_paths,"PROJECT_ROOT",self.budget.path))
        self.roots_calls=[]
        def roots(folders):
            self.roots_calls.append(copy.deepcopy(folders))
            return {"gg":("GG AI Desktop",self.budget.path,None)}
        self.resources.enter_context(patch.object(self.vault,"roots",side_effect=roots))
        self.host=self.Host()
        self.publications=[]
        self.host.toolAdapterCatalogChanged.connect(self.publications.append)
        self.calls={"catalog":0,"reference":0}
        real_catalog=self.registry.tool_adapter_catalog
        real_reference=self.registry.tool_command_reference
        def catalog(*args,**kwargs):
            self.calls["catalog"]+=1
            return real_catalog(*args,**kwargs)
        def reference(*args,**kwargs):
            self.calls["reference"]+=1
            return real_reference(*args,**kwargs)
        self.resources.enter_context(patch.object(self.registry,"tool_adapter_catalog",side_effect=catalog))
        self.resources.enter_context(patch.object(self.registry,"tool_command_reference",side_effect=reference))
        self.qml_objects=[]
        self.addCleanup(self.destroy_qml)

    def tearDown(self):
        self.budget.check_budget()

    def destroy_qml(self):
        from PySide6.QtCore import QCoreApplication,QEvent
        if hasattr(self,"release_catalog"):
            self.release_catalog.set()
        reader=getattr(self.host,"_tool_adapter_catalog_reader",None)
        if reader is not None:
            reader.close()
            if reader._worker is not None:
                reader._worker.join(timeout=3)
                self.assertFalse(reader._worker.is_alive(),"Owned catalog reader did not close")
        for engine,component,window,palette_component,palette in self.qml_objects:
            window.hide();window.close();window.deleteLater()
            QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
            palette_component.deleteLater();component.deleteLater()
            QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
            engine.deleteLater()
            QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
        self.qml_objects.clear()
        self.host.deleteLater()
        QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def wait_until(self,predicate,seconds=3):
        from PySide6.QtCore import QEventLoop,QTimer
        if predicate():
            return
        loop=QEventLoop();poll=QTimer();poll.setInterval(5)
        def inspect():
            if predicate():loop.quit()
        poll.timeout.connect(inspect)
        deadline=QTimer();deadline.setSingleShot(True)
        deadline.timeout.connect(loop.quit)
        poll.start();deadline.start(int(seconds*1000))
        loop.exec()
        poll.stop();deadline.stop()
        self.assertTrue(predicate(),"Expected queued catalog result did not arrive")

    def reference(self,operation="scene",adapter="blender"):
        return json.loads(self.host.toolCommandReference(adapter,operation))

    def make_window(self,*,dirty=False):
        from PySide6.QtCore import QUrl
        from PySide6.QtQml import QQmlComponent,QQmlEngine
        from PySide6.QtQuick import QQuickWindow
        ws=source("workspace")
        main=source("main")
        names=("settingsContainsItem","floatingFocusCandidate","restoreFloatingFocus",
               "openWallet","closeWallet","closeCommandPalette",
               "refreshToolAdapterCatalog","acceptToolAdapterCatalog","toolReferenceRows","commandPaletteRows","quickOpenRows",
               "commandPaletteItems","executeCommand","openCommandPalette","openQuickOpen","openSettingsPage",
               "packagePlain","addPackageSourceReference","stageWorkbenchDraft","boundedContextString","buildContextSnapshotJson")
        functions="\n".join(main_function(main,n).replace('} catch (error) { return false }',
            '} catch (error) { root.referenceDraftError=String(error); return false }')
            if n=='addPackageSourceReference' else main_function(main,n) for n in names)
        # Tool-reference scenarios intentionally have no package contribution;
        # retain an injected real package function if a broader fixture adds it.
        if not re.search(r"\bfunction\s+packageCommandRows\s*\(",functions):
            functions+="\n    function packageCommandRows(){return []}\n"
        workspace_names=("openVaultFile","loadVaultBuffer","saveVaultBuffer","saveCodeBuffer","contextSnapshot","packageSourceAttribution",
                         "activate","resetAuthoringBuffer","clearExternalChange")
        workspace_functions="\n".join(main_function(ws,n).replace("root.","peer.") for n in workspace_names)
        assigned=set(re.findall(r"peer\.([A-Za-z_]\w*)\s*=",workspace_functions))
        assigned.update(("currentObjectId","currentObjectType","currentObjectProvenance","currentIndex",
                         "vaultFiles","vaultDocument","hostKind","nextInstanceSerial","editorDirty",
                         "editorLoaded","editorBaseText","liveAidEvidenceSummary","liveFeedbackEnabled"))
        assigned.update(("webSessionNotice","ordinaryWebLiveLimit","recentWebIds","currentObjectSourcePath",
                         "editorRevision","editorLine","editorColumn","liveAidDiagnostics","externalChangePending"))
        assigned-={"codeSaveAvailable"}
        declarations="\n".join("property var "+name+": null" for name in sorted(assigned))
        availability=re.search(r"(?m)^    readonly property bool codeSaveAvailable:\n((?:        .*\n)+)",ws).group(1).strip().replace("root.","peer.")
        readonly=re.search(r"(?m)^\s*readOnly: root\.vaultDocument[^\n]+",ws).group(0).strip().replace("root.","peer.")
        fixture="""import QtQuick
import QtQuick.Controls
ApplicationWindow {
 id:root;visible:true;width:1000;height:720
 property var commandPalette:null
 property bool commandPaletteOpen:false
 property var commandPalettePreviousFocus:null
 property var walletPreviousFocus:null
 property string commandPaletteMode:"COMMAND"
 property var toolAdapterCatalogData:({operations:[]})
 property int toolAdapterCatalogGeneration:0
 property var surfaceHost:null
 property var workspace:peer
 property bool settingsOpen:false
 property bool walletOpen:false
 property real walletX:-1;property real walletY:-1
 property string engineTarget:"GPT_TUI"
 property bool visualLayoutLocked:true
 property string visualSelectedSurface:""
 property string chatSessionsJson:"[]"
 property int ordinaryWrites:0
 property var actions:[]
 property var stagedDrafts:[]
 property var syncedSnapshots:[]
 property string referenceDraftError:""
 property string narrowPane:"WORKSPACE"
 property var nativeDrafts:[]
 property var nativeFixture:nativeHost
 QtObject {id:nativeHost
  signal toolAdapterCatalogChanged(string payload)
  function gptTuiWrite(text){root.nativeDrafts=root.nativeDrafts.concat([text])}
  function grokTuiWrite(text){root.nativeDrafts=root.nativeDrafts.concat([text])}
 }
 signal contextSnapshotSync(string raw)
 onContextSnapshotSync:function(raw){root.syncedSnapshots=root.syncedSnapshots.concat([raw])}
 ListModel {id:chatModel}
 Connections {target:root.surfaceHost
  function onToolAdapterCatalogChanged(payload){root.acceptToolAdapterCatalog(payload)}
 }
 QtObject {id:settingsPopup;property string page:"";property string searchText:""}
 QtObject {id:walletPopup}
 Item {id:composer;function setDraft(text){root.stagedDrafts=root.stagedDrafts.concat([text])}}
 QtObject {
  id:writeHost
  property int writes:0
  property int reads:0
  property var readbackDocument:null
  function dataVaultRead(){reads+=1;return JSON.stringify(readbackDocument)}
  function dataVaultSave(){writes+=1;throw new Error("WRITE_CALLBACK_REACHED")}
 }
 Item {
  id:peer
  DECLARATIONS
  property bool codeAuthoringActive:true
  readonly property bool codeSaveAvailable:AVAILABILITY
  readonly property string bufferText:codeEditor.text
  property var objects:[]
  signal activeObjectChanged(string objectId,string title)
  TextEdit {id:codeEditor;objectName:"ownedReferenceEditor";text:"Owned old buffer";width:600;height:100;READONLY}
  ListModel {id:workspaceObjects
   ListElement {objectId:"old";title:"Owned old";objectType:"CODE_FILE";provenanceClass:"REAL_UI_STATE";sourcePath:"";activityState:"IDLE"}
  }
  function objectCount(){return workspaceObjects.count}
  function quickOpenRows(){return objects.slice()}
  function clearObjectActivities(){}
  function syncObjectActivities(){}
  function updateEditorCursor(){}
  function hostKindForType(type){return "CODE"}
  function rememberWebActivation(id){}
  function openScratchBuffer(){}
  function refreshSiteFiles(){}
  function openSiteFile(path){}
  function scheduleLiveAidAnalysis(){}
  function scratchHost(){return writeHost}
  function saveScratchBuffer(){root.ordinaryWrites+=1;return true}
  function runCodeCheck(){root.actions=root.actions.concat(["check"])}
  function setHostKind(kind){hostKind=kind}
  function focusObject(id){}
  WORKSPACE_FUNCTIONS
 }
 function workbenchExtensionRows(){return []}
 function workbenchHostEnabled(){return false}
 function openSettings(){settingsOpen=true}
 function raiseFloatingPanel(){}
 function pullCryptoStatus(){}
 function setVisualLock(){}
 function resetVisualStandard(){}
 function openVisualSource(){}
 function toggleAppFullscreen(){}
 function requestShellReload(){}
 function persistDesktopSettings(){ordinaryWrites+=1}
 function resumeChatSessionFromPalette(){}
 FUNCTIONS
}""".replace("DECLARATIONS",declarations).replace("AVAILABILITY",availability).replace("READONLY",readonly).replace("WORKSPACE_FUNCTIONS",workspace_functions).replace("FUNCTIONS",functions)
        engine=QQmlEngine();warnings=[]
        engine.warnings.connect(lambda rows:warnings.extend(row.toString() for row in rows))
        component=QQmlComponent(engine);component.setData(fixture.encode(),QUrl())
        self.assertTrue(component.isReady(),[r.toString() for r in component.errors()])
        window=component.create();self.assertIsNotNone(window)
        window.setProperty("surfaceHost",self.host)
        palette_path=PROJECT/"qml/components/CommandPalette.qml"
        palette_component=QQmlComponent(engine)
        palette_override=os.environ.get("GG_COMMAND_UI_TEST_PALETTE")
        palette_source=(Path(palette_override) if palette_override else palette_path).read_text(encoding="utf-8")
        palette_component.setData(palette_source.encode(),QUrl.fromLocalFile(str(palette_path)))
        self.assertTrue(palette_component.isReady(),[r.toString() for r in palette_component.errors()])
        palette=palette_component.createWithInitialProperties({"parent":window.contentItem()})
        self.assertIsNotNone(palette)
        window.setProperty("commandPalette",palette)
        self.qml_objects.append((engine,component,window,palette_component,palette))
        self.window=window;self.palette=palette;self.warnings=warnings
        self.palette.commandRequested.connect(
            lambda identity:self.js("executeCommand("+json.dumps(identity)+")"))
        self.js("workspace.currentIndex=0;workspace.currentObjectId='old';workspace.currentObjectType='CODE_FILE';"
                "workspace.currentObjectProvenance='REAL_UI_STATE';workspace.hostKind='CODE';"
                "workspace.vaultFiles={};workspace.vaultDocument=null;workspace.nextInstanceSerial=1;"
                "workspace.editorLoaded=true;workspace.editorDirty="+str(dirty).lower()+";"
                "commandPalette.width=width;commandPalette.height=height;"
                "commandPalette.commands=Qt.binding(function(){return root.commandPaletteItems()});"
                "commandPalette.visible=Qt.binding(function(){return root.commandPaletteOpen})")
        self.assertEqual(self.calls["catalog"],0,"Catalog loaded before ordinary palette open")
        self.js("openCommandPalette()");self.app.processEvents()
        if not getattr(self,"keep_catalog_blocked",False):
            self.wait_until(lambda:bool(self.js("toolAdapterCatalogData.operations.length")))
        self.assertFalse(self.warnings,self.warnings)

    def js(self,expression,item=None):
        from PySide6.QtQml import QQmlExpression,qmlContext
        item=item or self.window
        call=QQmlExpression(qmlContext(item),item,expression);value=call.evaluate()
        self.assertFalse(call.hasError(),call.error().toString())
        if isinstance(value,tuple):value=value[0]
        return value.toVariant() if hasattr(value,"toVariant") else value

    def row(self,operation="scene"):
        return next(r for r in self.js("commandPaletteRows()") if r.get("toolAdapter")=="blender"
                    and r.get("toolOperation")==operation)

    def execute(self,operation="scene"):
        return self.js("executeCommand("+json.dumps(self.row(operation)["id"])+")")

    def old_state(self):
        return self.js("({id:workspace.currentObjectId,index:workspace.currentIndex,"
                       "text:workspace.bufferText,dirty:workspace.editorDirty,count:workspace.objectCount(),"
                       "document:workspace.vaultDocument})")

    def test_host_catalog_delegates_real_static_registry_without_action_authority(self):
        from backend import application_paths
        with patch.object(application_paths,"PROJECT_ROOT",PROJECT):
            request=json.loads(self.host.toolAdapterCatalog())
            self.assertEqual(request["schema"],"gg.workbench.tool-catalog-request.v1")
            self.assertEqual(request["state"],"PENDING")
            self.wait_until(lambda:bool(self.publications))
        publication=json.loads(self.publications[-1])
        self.assertEqual(publication["generation"],request["generation"])
        value=publication["catalog"]
        self.assertEqual(value["schema"],"gg.workbench.tool-adapters.v1")
        self.assertEqual(value["action_authority"],"NONE")
        self.assertEqual(value["execution"],"NOT_AVAILABLE")
        self.assertEqual(len(value["adapters"]),14)
        self.assertEqual(self.calls,{"catalog":1,"reference":0})
        self.assertTrue(any(row["adapter"]=="blender" for row in value["operations"]))
        self.assertEqual(self.roots_calls,[])

    def test_host_uses_raw_byte_revision_and_independent_readonly_document(self):
        originals=[]
        read=self.vault.read_file
        def observe(*args):
            result=read(*args);originals.append(result);return result
        with patch.object(self.vault,"read_file",side_effect=observe):
            first=self.reference()
        self.assertEqual(first["schema"],"gg.workbench.command-reference-document.v1")
        document=first["document"];reference=first["reference"]
        self.assertFalse(document["editable"]);self.assertTrue(originals[0]["editable"])
        self.assertEqual(document["revision"],hashlib.sha256(self.reference_path.read_bytes()).hexdigest())
        self.assertNotEqual(document["revision"],hashlib.sha256(document["text"].encode()).hexdigest())
        self.assertEqual(reference["source_sha256"],document["revision"])
        self.assertEqual(document["commandReference"],reference)
        document["links"].append({"path":"owned-mutated-result"})
        self.assertEqual(self.reference()["document"]["links"],[])
        self.assertTrue(all(folders==[] for folders in self.roots_calls))

    def test_host_unknown_and_malicious_targets_have_no_arbitrary_read_or_private_error(self):
        with patch.object(self.vault,"read_file",side_effect=AssertionError("UNREGISTERED_READ")):
            for adapter,operation in (("../outside","scene"),("blender","../../private"),("blender","missing")):
                with self.subTest(adapter=adapter,operation=operation):
                    self.assertEqual(self.reference(operation,adapter),{"error":"TOOL_COMMAND_UNREGISTERED"})
        expected=self.registry.tool_command_reference("blender","scene")
        for malicious in ("../../outside.py","C:/private.py","backend/private/../../secrets.py"):
            bad=dict(expected,path=malicious)
            with patch.object(self.registry,"tool_command_reference",return_value=bad),patch.object(self.vault,"read_file",side_effect=AssertionError("BAD_PATH_READ")):
                self.assertEqual(self.reference(),{"error":"TOOL_REFERENCE_INVALID"})

    def test_host_missing_text_failed_read_and_source_change_are_bounded(self):
        for fake in ({"source":"owned","label":"owned.py","revision":"a"*64},
                     {"text":"owned","source":"owned","label":"owned.py"}):
            with self.subTest(fake=list(fake)),patch.object(self.vault,"read_file",return_value=fake):
                self.assertEqual(self.reference(),{"error":"TOOL_REFERENCE_TEXT_UNAVAILABLE"})
        with patch.object(self.vault,"read_file",side_effect=OSError("PRIVATE_VALUE_DO_NOT_SHOW")):
            result=self.reference();self.assertEqual(result,{"error":"TOOL_REFERENCE_UNAVAILABLE"})
            self.assertNotIn("PRIVATE_VALUE",json.dumps(result))
        resolve=self.registry.tool_command_reference
        def changed(*args,**kwargs):
            ref=resolve(*args,**kwargs)
            self.reference_path.write_bytes(self.reference_path.read_bytes()+b"\r\n# owned race\r\n")
            return ref
        with patch.object(self.registry,"tool_command_reference",side_effect=changed):
            self.assertEqual(self.reference(),{"error":"TOOL_REFERENCE_CHANGED"})

    def test_real_palette_loads_catalog_only_on_open_and_searches_effect_metadata(self):
        from backend import application_paths
        # This metadata-only case reads all real definitions; reference-opening
        # cases keep their smaller owned Blender source and file allowlist.
        self.resources.enter_context(patch.object(application_paths,"PROJECT_ROOT",PROJECT))
        self.make_window()
        self.assertEqual(self.calls["catalog"],1)
        for text in ("blender scene","blender clean","ändring blender input"):
            self.palette.setProperty("query",text)
            self.app.processEvents()
            self.assertTrue(self.js("filteredCommands()",self.palette),text)
        self.assertEqual(self.calls["catalog"],1)
        self.assertEqual(self.calls["reference"],0)
        row=self.row("clean")
        self.assertIn("Läsvariant",row["description"])
        self.assertIn("apply",row["description"])
        self.assertFalse("action_authority" in row)
        help_row=next(item for item in self.js("commandPaletteRows()")
                      if item.get("toolAdapter")=="terminal" and item.get("toolOperation")=="help")
        self.assertIn("Verktygsexempel:",help_row["description"])
        self.assertIn("--json --command help",help_row["description"])
        self.assertIn('"requires_initialized_service":false',help_row["description"])
        self.assertEqual(self.calls["reference"],0)
        self.js("openQuickOpen()");self.assertEqual(self.calls["catalog"],1)
        self.js("openCommandPalette()");self.wait_until(lambda:self.calls["catalog"]==2)
        self.assertFalse(self.warnings,self.warnings)

    def test_actual_dispatch_opens_current_reference_readonly_and_real_save_guard(self):
        self.make_window()
        old=self.old_state()
        row=self.row()
        # A path smuggled through cached metadata is ignored by execution.
        self.js("toolAdapterCatalogData.operations.forEach(function(r){r.path='../../private.py';"
                "r.reference={path:'../../private.py',source_sha256:'invalid'}})")
        self.assertIs(self.execute(),True)
        self.assertEqual(self.calls["reference"],2)
        self.assertEqual(self.js("workspace.vaultDocument.editable"),False)
        self.assertIn("gg_blender_mcp.py",self.js("workspace.vaultDocument.label"))
        self.assertNotEqual(self.js("workspace.currentObjectId"),old["id"])
        self.assertFalse(self.window.property("commandPaletteOpen"))
        self.assertIs(self.js("workspace.saveCodeBuffer()"),False)
        self.assertEqual(self.js("writeHost.writes"),0)
        self.assertEqual(self.window.property("ordinaryWrites"),0)
        from PySide6.QtCore import Qt
        from PySide6.QtQuick import QQuickItem
        from PySide6.QtTest import QTest
        editor=self.window.findChild(QQuickItem,"ownedReferenceEditor")
        self.assertTrue(editor.property("readOnly"))
        document=self.js("workspace.vaultDocument")
        line=document["commandReference"]["line"]
        prefix="\n".join(document["text"].split("\n")[:line-1])+"\n"
        expected=len(prefix.encode("utf-16-le"))//2
        self.assertEqual(editor.property("cursorPosition"),expected)
        before=editor.property("text")
        editor.forceActiveFocus()
        QTest.keyClick(self.window,Qt.Key_A)
        self.assertEqual(editor.property("text"),before)
        self.assertFalse(self.warnings,self.warnings)

    def test_dirty_editor_blocks_before_reference_read_and_preserves_selection(self):
        self.make_window(dirty=True);old=self.old_state()
        self.assertIs(self.execute(),False)
        self.assertEqual(self.calls["reference"],0)
        self.assertEqual(self.old_state(),old)
        self.assertTrue(self.window.property("commandPaletteOpen"))
        self.assertIn("Spara",self.palette.property("statusMessage"))

    def test_failed_and_stale_reference_keeps_palette_query_and_old_buffer(self):
        self.make_window()
        self.palette.setProperty("query","blender scene")
        old=self.old_state()
        # Definitions disappear after discovery. Fresh resolution must reject.
        self.reference_path.write_text("TOOLS=[]\n",encoding="utf-8")
        self.assertIs(self.execute(),False)
        self.assertEqual(self.calls["reference"],1)
        self.assertEqual(self.old_state(),old)
        self.assertTrue(self.window.property("commandPaletteOpen"))
        self.assertEqual(self.palette.property("query"),"blender scene")
        self.assertIn("TOOL_COMMAND_UNREGISTERED",self.palette.property("statusMessage"))
        self.assertFalse(self.warnings,self.warnings)

    def test_existing_editable_vault_tab_becomes_readonly_without_duplicate_tab(self):
        self.make_window()
        self.assertIs(self.execute(),True)
        current=self.js("workspace.currentObjectId");count=self.js("workspace.objectCount()")
        self.js("workspace.vaultDocument=Object.assign({},workspace.vaultDocument,{editable:true})")
        self.assertTrue(self.js("workspace.codeSaveAvailable"))
        self.js("openCommandPalette()")
        self.wait_until(lambda:bool(self.js("toolAdapterCatalogData.operations.length")))
        self.assertIs(self.execute(),True)
        self.assertEqual(self.js("workspace.currentObjectId"),current)
        self.assertEqual(self.js("workspace.objectCount()"),count)
        self.assertFalse(self.js("workspace.vaultDocument.editable"))
        self.assertFalse(self.js("workspace.codeSaveAvailable"))
        self.assertIs(self.js("workspace.saveCodeBuffer()"),False)
        self.assertEqual(self.js("writeHost.writes"),0)

    def test_failed_catalog_keeps_regular_commands_and_has_no_private_error(self):
        self.make_window()
        with patch.object(self.registry,"tool_adapter_catalog",side_effect=ValueError("PRIVATE_LOCATION")):
            self.js("openCommandPalette()");self.app.processEvents()
            self.wait_until(lambda:len(self.publications)>=2)
            self.app.processEvents()
        self.assertFalse(any(row.get("toolReference") for row in self.js("commandPaletteRows()")))
        self.assertTrue(any(row["id"]=="workbench.openSettings" for row in self.js("commandPaletteRows()")))
        self.assertTrue(self.window.property("commandPaletteOpen"))
        self.assertIn("Verktygsreferenserna",self.palette.property("statusMessage"))
        self.assertNotIn("PRIVATE",self.palette.property("statusMessage"))


    def block_catalog(self):
        entered=threading.Event();finished=threading.Event()
        self.release_catalog=threading.Event()
        previous=self.registry.tool_adapter_catalog
        def blocked(*args,**kwargs):
            entered.set()
            try:
                if not self.release_catalog.wait(2.5):
                    raise AssertionError("OWNED_CATALOG_BLOCK_NOT_RELEASED")
                return previous(*args,**kwargs)
            finally:
                finished.set()
        self.resources.enter_context(patch.object(self.registry,"tool_adapter_catalog",side_effect=blocked))
        return entered,finished

    def test_blocked_catalog_keeps_qt_timer_keyboard_query_and_selected_identity(self):
        from PySide6.QtCore import QTimer,Qt
        from PySide6.QtTest import QTest
        entered,finished=self.block_catalog();self.keep_catalog_blocked=True
        self.make_window();self.wait_until(entered.is_set)
        self.assertFalse(finished.is_set(),"A blocked catalog prevented the ordinary palette opening")
        self.palette.setProperty("query","inställningar")
        self.app.processEvents()
        first=self.js("selectedCommandId()",self.palette)
        QTest.keyClick(self.window,Qt.Key_Down)
        QTest.keyClick(self.window,Qt.Key_Down)
        chosen=self.js("selectedCommandId()",self.palette)
        self.assertNotEqual(chosen,first,"Real keyboard input did not change selection while reader was blocked")
        ticks=[];timer=QTimer();timer.setInterval(1);timer.timeout.connect(lambda:ticks.append(True));timer.start()
        self.wait_until(lambda:len(ticks)>=3);timer.stop()
        self.assertFalse(finished.is_set())
        self.assertFalse(self.release_catalog.is_set())
        self.release_catalog.set()
        self.wait_until(lambda:bool(self.js("toolAdapterCatalogData.operations.length")))
        self.assertEqual(self.palette.property("query"),"inställningar")
        self.assertEqual(self.js("selectedCommandId()",self.palette),chosen)
        QTest.keyClick(self.window,Qt.Key_Return)
        self.assertTrue(self.window.property("settingsOpen"))
        self.assertEqual(self.js("settingsPopup.page"),chosen[len("settings."):])
        self.assertEqual(self.calls["reference"],0)
        self.assertFalse(self.warnings,self.warnings)

    def test_reader_has_one_worker_one_replaceable_request_and_latest_publication(self):
        entered,finished=self.block_catalog()
        first=json.loads(self.host.toolAdapterCatalog())
        self.wait_until(entered.is_set)
        reader=self.host._tool_adapter_catalog_reader
        worker=reader._worker
        requests=[json.loads(self.host.toolAdapterCatalog()) for _ in range(20)]
        newest=requests[-1]["generation"]
        self.assertIs(reader._worker,worker)
        self.assertEqual(reader._pending,newest)
        self.assertTrue(worker.is_alive())
        self.assertFalse(finished.is_set())
        self.release_catalog.set()
        self.wait_until(lambda:bool(self.publications))
        self.assertEqual(len(self.publications),1)
        publication=json.loads(self.publications[-1])
        self.assertEqual(publication["generation"],newest)
        self.assertNotEqual(publication["generation"],first["generation"])
        self.assertEqual(self.calls["catalog"],2,"Intermediate replacement requests expanded the queue")

    def test_reader_close_discards_active_and_pending_results_and_stops_normally(self):
        entered,finished=self.block_catalog()
        self.host.toolAdapterCatalog();self.wait_until(entered.is_set)
        reader=self.host._tool_adapter_catalog_reader
        self.host.toolAdapterCatalog()
        reader.close()
        self.assertIsNone(reader._pending)
        self.release_catalog.set()
        reader._worker.join(timeout=3)
        self.assertFalse(reader._worker.is_alive())
        self.app.processEvents()
        self.assertEqual(self.publications,[])
        self.assertEqual(self.calls["catalog"],1)
        self.assertEqual(json.loads(self.host.toolAdapterCatalog()),{"error":"TOOL_CATALOG_CLOSED"})

    def test_closed_palette_and_late_old_generation_cannot_replace_current_rows(self):
        entered,finished=self.block_catalog();self.keep_catalog_blocked=True
        self.make_window();self.wait_until(entered.is_set)
        self.palette.setProperty("query","blender scene")
        self.window.setProperty("commandPaletteOpen",False)
        self.release_catalog.set()
        self.wait_until(lambda:bool(self.publications))
        self.assertEqual(self.js("toolAdapterCatalogData.operations.length"),0)
        self.assertFalse(self.window.property("commandPaletteOpen"))
        old=json.loads(self.publications[-1])
        self.keep_catalog_blocked=False
        self.js("openCommandPalette()")
        self.wait_until(lambda:bool(self.js("toolAdapterCatalogData.operations.length")))
        before=self.js("toolAdapterCatalogData")
        stale=copy.deepcopy(old)
        stale["catalog"]["operations"].append(dict(adapter="blender",operation="stale_only",label="Stale data",
                                                    effect="UNKNOWN",read_only=False,read_variant=None,reference={}))
        self.host.toolAdapterCatalogChanged.emit(json.dumps(stale))
        self.app.processEvents()
        self.assertEqual(self.js("toolAdapterCatalogData"),before)

    def test_parent_definition_removed_after_leaf_read_is_not_a_current_reference(self):
        backend=self.budget.path/"backend";backend.mkdir()
        parent=backend/"terminal_service.py";leaf=backend/"gg_protocol_runtime.py"
        parent.write_text("from backend import gg_protocol_runtime\nCOMMANDS={'help':set()}\n"
                          "COMMANDS.update(gg_protocol_runtime.COMMANDS)\n",encoding="utf-8")
        leaf.write_text("COMMANDS={'owned.leaf':set()}\n",encoding="utf-8")
        before=leaf.read_bytes()
        read=self.vault.read_file
        def remove_parent_after_read(*args):
            doc=read(*args)
            parent.write_text("COMMANDS={'help':set()}\n",encoding="utf-8")
            return doc
        with patch.object(self.vault,"read_file",side_effect=remove_parent_after_read):
            result=self.reference("owned.leaf","terminal")
        self.assertEqual(result,{"error":"TOOL_COMMAND_UNREGISTERED"})
        self.assertEqual(leaf.read_bytes(),before,"The leaf must remain byte-identical in this race")
        self.assertEqual(self.calls["reference"],2)

    def test_reference_stays_readonly_across_real_reselection_and_explicit_open_preserves_intent(self):
        self.make_window();self.assertIs(self.execute(),True)
        index=self.js("workspace.currentIndex")
        original=self.js("workspace.vaultDocument")
        path=self.js("workspace.vaultFiles[workspace.currentObjectId].path")
        self.js("writeHost.readbackDocument=JSON.parse(JSON.stringify(workspace.vaultDocument));"
                "writeHost.readbackDocument.editable=true")
        self.js("workspace.activate(0)")
        self.js("workspace.activate("+str(index)+")")
        self.assertEqual(self.js("writeHost.reads"),1)
        self.assertTrue(self.js("writeHost.readbackDocument.editable"),"Readback source snapshot was mutated")
        self.assertFalse(self.js("workspace.vaultDocument.editable"))
        self.assertFalse(self.js("workspace.codeSaveAvailable"))
        self.assertIs(self.js("workspace.saveCodeBuffer()"),False)
        self.assertEqual(self.js("writeHost.writes"),0)
        from PySide6.QtQuick import QQuickItem
        editor=self.window.findChild(QQuickItem,"ownedReferenceEditor")
        self.assertTrue(editor.property("readOnly"))
        # A new ordinary Datavalv open is an explicit new opening per the
        # existing UI contract; it may choose the ordinary editable document.
        ordinary=copy.deepcopy(original);ordinary.pop("commandReference");ordinary["editable"]=True
        self.assertIs(self.js("workspace.openVaultFile('gg',"+json.dumps(path)+","+json.dumps(ordinary)+")"),True)
        self.assertFalse(self.js("workspace.vaultFiles[workspace.currentObjectId].readOnly"))
        self.assertTrue(self.js("workspace.codeSaveAvailable"))
        self.assertEqual(editor.property("cursorPosition"),0,"Ordinary documents gained reference navigation")
        self.js("workspace.editorDirty=true")
        before=self.old_state()
        self.assertIs(self.js("workspace.openVaultFile('gg',"+json.dumps(path)+","+json.dumps(original)+")"),False)
        self.assertEqual(self.old_state(),before,"An existing-tab open replaced unsaved content")

if __name__=="__main__":
    unittest.main()

