'''Owned actual scratch read/save, QML functions and directory callback regression.'''
import ast
from contextlib import ExitStack
import json,os,re,sys,tempfile,time,types,unittest
from pathlib import Path
from unittest.mock import patch
from backend.test_artifact_budget import ArtifactBudget
from tests.test_command_palette import main_function
from PySide6.QtCore import QObject,Signal,Slot,QFileSystemWatcher,QCoreApplication,QTimer
from PySide6.QtQml import QJSEngine
PROJECT=next(p for p in Path(__file__).resolve().parents if (p/'backend/chat_surface_host.py').is_file())
SOURCE=Path(os.environ.get('GG_SCRATCH_NOOP_HOST',PROJECT/'backend/chat_surface_host.py'))
METRICS=[]

def actual_host(scratch,other,secured):
    from backend.platform_files import NOFOLLOW,CLOEXEC,NONBLOCK
    tree=ast.parse(SOURCE.read_text(encoding='utf-8'))
    original=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='ChatSurfaceHost')
    wanted={'saveScratchFile','readScratchFile','watchLivePath','_live_allowed','_kind_for','_emit_live_file','_on_live_file','_on_live_dir'}
    methods=[n for n in original.body if isinstance(n,ast.FunctionDef) and n.name in wanted]
    assert {n.name for n in methods}==wanted
    definition=ast.ClassDef(name='ActualScratchHost',bases=[ast.Name(id='QObject',ctx=ast.Load())],keywords=[],
        body=ast.parse('workspaceFileChanged=Signal(str,str,str)\n').body+methods,decorator_list=[])
    scope=dict(QObject=QObject,Signal=Signal,Slot=Slot,Path=Path,os=os,SCRATCH_ROOT=scratch,
        _SCRATCH_NAME=re.compile(r'^[A-Za-z0-9._-]{1,80}$'),secure_open=secured,
        NOFOLLOW=NOFOLLOW,CLOEXEC=CLOEXEC,NONBLOCK=NONBLOCK,GROK_CWD=other,
        web_surface=types.SimpleNamespace(SITE_ROOT=other,IMPORT_DROP=other/'drop'))
    exec(compile(ast.fix_missing_locations(ast.Module(body=[definition],type_ignores=[])),
        '<actual owned scratch methods>','exec'),scope)
    actual=scope['ActualScratchHost']
    class Probe(actual):
        @Slot(str,result=str)
        def readScratchFile(self,name):
            self.counts['reads']+=1;return super().readScratchFile(name)
        @Slot(str,str,result=str)
        def saveScratchFile(self,name,text):
            self.counts['save_calls']+=1;return super().saveScratchFile(name,text)
    return Probe

class ScratchNoopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QCoreApplication.instance() or QCoreApplication([])
    def setUp(self):
        import backend
        from backend import platform_files
        self.resources=ExitStack();self.addCleanup(self.resources.close)
        outer=self.resources.enter_context(tempfile.TemporaryDirectory(prefix='gg-scratch-case-'))
        self.budget=self.resources.enter_context(ArtifactBudget(Path(outer)))
        self.scratch=self.budget.path/'scratch';self.scratch.mkdir()
        self.other=self.budget.path/'other';self.other.mkdir()
        self.file=self.scratch/'untitled.txt';self.file.write_bytes(b'')
        self.counts=dict(reads=0,save_calls=0,write_opens=0,read_opens=0,directory_callbacks=0,
            native_directory_callbacks=0,native_file_callbacks=0,cap_hit=False,heartbeat=0)
        self.read_error=False;self.write_error=False
        def secured(path,flags,*args,**kwargs):
            writing=bool(flags & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC))
            self.counts['write_opens' if writing else 'read_opens']+=1
            if writing and self.write_error:raise PermissionError('Owned write failure')
            if not writing and self.read_error:raise PermissionError('Owned read failure')
            return platform_files.secure_open(path,flags,*args,**kwargs)
        self.host=actual_host(self.scratch,self.other,secured)();self.host.counts=self.counts
        self.host._fs_suppress=set();self.host._fs=QFileSystemWatcher(self.host)
        self.host._fs.addPath(str(self.scratch));self.host._fs.blockSignals(True)
        for name in ('desktop_operator','web_operator'):
            module=types.ModuleType('backend.'+name);module.ROOT=self.other/name
            self.resources.enter_context(patch.dict(sys.modules,{'backend.'+name:module}))
            self.resources.enter_context(patch.object(backend,name,module,create=True))
        self.host._fs.directoryChanged.connect(self.native_directory)
        self.host._fs.fileChanged.connect(self.native_file)
        self.engine=QJSEngine();self.engine.globalObject().setProperty('host',self.engine.newQObject(self.host))
        source=(PROJECT/'qml/components/WorkspaceSurface.qml').read_text(encoding='utf-8')
        names=('scratchFileName','stripSlashCommandTemplate','saveScratchAs','saveScratchBuffer','clearExternalChange',
            'externalChangeMatchesCurrent','queueExternalFile','applyQueuedExternalChange','keepExternalBuffer',
            'openScratchBuffer','applyExternalFile','updateEditorCursor')
        template=re.search(r'readonly property string slashCommandTemplate:\s*([\s\S]*?)\n\n    function stripSlashCommandTemplate',source).group(1)
        self.js('''var root={vaultDocument:null,currentObjectType:'CODE_FILE',currentObjectProvenance:'REAL_UI_STATE',
 currentObjectId:'ws.file.scratch.1',currentObjectTitle:'untitled.txt',currentIndex:0,editorLoaded:false,
 editorDirty:false,editorBaseText:'',_applyingExternal:false,hostKind:'CODE',siteRelativePath:'',sitePreviewRunning:false};
 var codeEditor={text:'',cursorPosition:0};
 var workspaceObjects={setProperty:function(index,key,value){if(key==='title')root.currentObjectTitle=value}};
 var externalChangeTimer={restart:function(){}};
 root.scratchHost=function(){return host};root.refreshSiteFiles=function(){};root.openSiteFile=function(){};
 root.saveSiteBuffer=function(){return false};root.saveVaultBuffer=function(){return false};''')
        self.js('root.slashCommandTemplate='+template)
        for name in names:
            function=main_function(source,name)
            self.js('root.'+name+'='+function+';')
        self.host.workspaceFileChanged.connect(lambda path,text,kind:self.js('root.queueExternalFile('
            +','.join(json.dumps(v) for v in (path,text,kind))+')'))
        self.heartbeat=QTimer();self.heartbeat.setInterval(10)
        self.heartbeat.timeout.connect(self.beat);self.heartbeat.start()
        self.addCleanup(self.destroy)
    def beat(self):self.counts['heartbeat']+=1
    def destroy(self):
        self.heartbeat.stop();self.host._fs.blockSignals(True)
        paths=self.host._fs.files()+self.host._fs.directories()
        if paths:self.host._fs.removePaths(paths)
        self.engine.deleteLater();self.host.deleteLater();self.heartbeat.deleteLater()
        self.app.sendPostedEvents(None,0);self.app.processEvents()
    def tearDown(self):self.budget.check_budget()
    def js(self,code):
        result=self.engine.evaluate(code)
        self.assertFalse(result.isError(),result.toString())
        return result.toVariant()
    def spin(self,seconds=.1):
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:self.app.processEvents()
    def native_directory(self,path):
        self.counts['native_directory_callbacks']+=1;self.directory(path)
    def native_file(self,path):
        self.counts['native_file_callbacks']+=1;self.host._on_live_file(path)
    def directory(self,path):
        self.counts['directory_callbacks']+=1
        if self.counts['directory_callbacks']>12:
            self.counts['cap_hit']=True;self.host._fs.blockSignals(True);return
        self.host._on_live_dir(path)
    def record(self,label):METRICS.append(dict(case=label,**self.counts))
    def test_unchanged_open_and_actual_directory_callback_do_not_rewrite(self):
        self.js('root.openScratchBuffer()');self.directory(str(self.scratch))
        self.record('unchanged_open_and_actual_callback')
        self.assertEqual(self.counts['reads'],2);self.assertEqual(self.counts['write_opens'],0)
        self.assertEqual(self.file.read_bytes(),b'')
        self.assertEqual(self.host._fs_suppress,set())
    def test_native_watcher_remains_active_and_callback_chain_reaches_rest(self):
        self.host._fs.blockSignals(False)
        self.js('root.openScratchBuffer()');self.directory(str(self.scratch));self.spin(.18)
        settled=self.counts['directory_callbacks'];writes=self.counts['write_opens'];self.spin(.08)
        self.record('native_watcher_observation')
        self.assertEqual(self.counts['write_opens'],0)
        self.assertEqual(self.counts['directory_callbacks'],settled)
        self.assertEqual(self.counts['write_opens'],writes)
        self.assertFalse(self.counts['cap_hit']);self.assertGreater(self.counts['heartbeat'],0)
        self.assertFalse(self.host._fs.signalsBlocked())
        self.assertIn(str(self.scratch),self.host._fs.directories())
    def test_actual_autosave_target_persists_changed_bytes_then_noops(self):
        self.js('root.openScratchBuffer()');template=self.js('codeEditor.text')
        before=self.counts['write_opens']
        self.js('codeEditor.text='+json.dumps(template+'Owned user edit \U0001f34d\n')+';root.editorDirty=true')
        # Call the exact existing scratchLiveTimer target, without claiming a key event.
        self.assertTrue(self.js('root.saveScratchBuffer()'))
        self.assertEqual(self.file.read_text(encoding='utf-8'),'Owned user edit \U0001f34d\n')
        self.assertEqual(self.counts['write_opens']-before,1)
        self.assertIs(self.js('root.editorDirty'),False)
        self.assertTrue(self.js('root.saveScratchBuffer()'));self.record('actual_autosave_target')
        self.assertEqual(self.counts['write_opens']-before,1)
    def test_external_file_event_applies_without_rewrite_and_dirty_buffer_waits(self):
        self.js('root.openScratchBuffer()');self.host._fs_suppress.clear();before=self.counts['write_opens']
        self.file.write_text('Owned external change\n',encoding='utf-8',newline='\n');self.host._on_live_file(str(self.file))
        self.assertTrue(self.js('root.applyQueuedExternalChange()'))
        self.assertEqual(self.js('codeEditor.text'),'Owned external change\n')
        self.js('codeEditor.text="Owned unsaved buffer";root.editorDirty=true')
        self.file.write_text('Owned newer external change\n',encoding='utf-8',newline='\n');self.host._on_live_file(str(self.file))
        self.assertIs(self.js('root.externalChangePending'),True)
        self.assertEqual(self.js('codeEditor.text'),'Owned unsaved buffer')
        self.assertTrue(self.js('root.applyQueuedExternalChange()'))
        self.assertEqual(self.js('codeEditor.text'),'Owned newer external change\n')
        self.record('external_event_and_dirty_guard');self.assertEqual(self.counts['write_opens'],before)
    def test_missing_file_changed_unicode_and_raw_bytes_are_saved(self):
        self.file.unlink();self.assertEqual(self.host.saveScratchFile('untitled.txt','Owned \U0001f34d'),str(self.file))
        self.assertEqual(self.file.read_bytes(),'Owned \U0001f34d'.encode())
        before=self.counts['write_opens'];suppressed=set(self.host._fs_suppress)
        self.assertEqual(self.host.saveScratchFile('untitled.txt','Owned \U0001f34d'),str(self.file))
        self.assertEqual(self.host._fs_suppress,suppressed)
        self.assertEqual(self.counts['write_opens'],before)
        self.file.write_bytes(b'\xff');self.host.saveScratchFile('untitled.txt','\ufffd')
        self.assertEqual(self.file.read_bytes(),'\ufffd'.encode());self.record('missing_unicode_and_raw')
    def test_read_error_keeps_write_path_write_error_and_limits_are_preserved(self):
        self.read_error=True
        self.assertEqual(self.host.saveScratchFile('untitled.txt','Owned changed'),str(self.file))
        self.assertEqual(self.file.read_bytes(),b'Owned changed')
        self.read_error=False;self.write_error=True;suppressed=set(self.host._fs_suppress)
        with self.assertRaises(PermissionError):self.host.saveScratchFile('untitled.txt','Owned different')
        self.assertEqual(self.file.read_bytes(),b'Owned changed');self.assertEqual(self.host._fs_suppress,suppressed)
        before=self.counts['write_opens']
        self.assertEqual(self.host.saveScratchFile('../escape.txt','bad'),'')
        self.assertEqual(self.host.saveScratchFile('untitled.txt','x'*(1048576+1)),'')
        self.assertEqual(self.counts['write_opens'],before);self.record('errors_and_bounds')
if __name__=='__main__':unittest.main()
