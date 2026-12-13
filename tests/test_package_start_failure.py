"""Actual offscreen QML controller, typed inert slots; no export/provider/global IO."""
from __future__ import annotations
import contextlib, json, os, sys, tempfile, unittest
from pathlib import Path

ROOT = (Path(os.environ["GG_FOCUS_PROJECT_ROOT"]) if os.environ.get("GG_FOCUS_PROJECT_ROOT")
        else next(parent for parent in Path(__file__).resolve().parents if (parent / "backend").is_dir()))
SOURCE = Path(os.environ.get("GG_FOCUS_SOURCE_ROOT", ROOT))
sys.path.insert(0,str(ROOT))
os.environ.update(QT_QPA_PLATFORM='offscreen',QT_QUICK_BACKEND='software',
                  QT_QUICK_CONTROLS_STYLE='Basic',QML_DISABLE_DISK_CACHE='1')
from PySide6.QtCore import QObject,Slot,Signal,QUrl,QCoreApplication,QEvent
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest
from PySide6.QtQml import QQmlApplicationEngine,QQmlComponent,QQmlExpression,QJSValue,qmlContext
from backend.test_artifact_budget import ArtifactBudget
from tests.test_desktop_dialog_operator import QML as KNOWN_WORKING_QML

PUBLIC_FAILURES = ('PACKAGE_TRANSFER_SOURCE_STALE', 'PACKAGE_OPERATION_BUSY', 'PACKAGE_TRANSFER_SELECTION_INVALID', 'PACKAGE_HOST_CLOSED', 'PACKAGE_REQUEST_UNAVAILABLE', 'PACKAGE_TRANSFER_RECEIPT_INVALID', 'PACKAGE_TRANSFER_PUBLISHED_PACKAGE_UNVERIFIED')
PRIVATE_MARKER='PRIVATE_TEST_DIAGNOSTIC_NEVER_PUBLIC'


class Standin(QObject):
    workbenchPackageResultChanged=Signal(str)
    def __init__(self,engine,agent=False):
        super().__init__();self.engine=engine;self.mode='normal';self.calls=0;self.agent=agent
    @Slot(result=bool)
    def desktopAgentInputActive(self):return self.agent
    @Slot(str,str,result=str)
    def exportWorkbenchPackage(self,reference,destination):
        self.calls+=1
        if self.mode=='throws-private':
            self.engine.throwError(QJSValue.GenericError,PRIVATE_MARKER)
            return ''
        if self.mode=='malformed-json':return '{'+PRIVATE_MARKER
        if self.mode=='null':return 'null'
        if self.mode=='array':return '[]'
        if self.mode=='bad-receipt':return json.dumps({'schema':PRIVATE_MARKER,'generation':0})
        if self.mode=='private-error':return json.dumps({'error':PRIVATE_MARKER})
        if self.mode=='object-error':return json.dumps({'error':{'private':PRIVATE_MARKER}})
        if self.mode!='normal':return json.dumps({'error':self.mode})
        return json.dumps({'schema':'gg.workbench.package-request.v1','state':'PENDING',
                           'operation':'export','generation':1,'destination':destination})


class StartFailureTests(unittest.TestCase):
    controller_source=(SOURCE/"qml/components/PackageTransferController.qml").read_text(encoding="utf-8")
    agent_origin=False
    observed=[]
    @classmethod
    def setUpClass(cls):cls.app=QGuiApplication.instance() or QGuiApplication([])
    def setUp(self):
        self.resources=contextlib.ExitStack();self.addCleanup(self.resources.close)
        temp=self.resources.enter_context(tempfile.TemporaryDirectory(prefix='gg-start020-'))
        self.budget=self.resources.enter_context(ArtifactBudget(Path(temp),byte_cap=16*1024**2))
        self.parent=self.budget.path/'mapp';self.parent.mkdir()
        self.engine=QQmlApplicationEngine();self.messages=[]
        self.engine.warnings.connect(lambda rows:self.messages.extend(r.toString() for r in rows))
        self.engine.loadData(KNOWN_WORKING_QML.encode(),QUrl('file:///owned-start020.qml'))
        self.window=self.engine.rootObjects()[0]
        self.component=QQmlComponent(self.engine)
        source=self.controller_source
        source=source.replace('        objectName: "packageTransferFolderPicker"',
            '        options: PackageDialogs.FolderDialog.DontUseNativeDialog\n        objectName: "packageTransferFolderPicker"',1)
        self.component.setData(source.encode(),QUrl.fromLocalFile(str(ROOT/'qml/components/PackageTransferController.qml')))
        self.assertTrue(self.component.isReady())
        self.controller=self.component.create();self.assertIsNotNone(self.controller)
        self.controller.setParent(self.window);self.controller.setParentItem(self.window.contentItem())
        for name in ('packageTransferFolderPicker','packageTransferBackgroundFolderPicker'):
            folder=self.controller.findChild(QObject,name)
            if folder is not None:folder.setProperty('currentFolder',QUrl.fromLocalFile(str(self.parent)))
        self.host=Standin(self.engine,self.agent_origin);self.controller.setProperty('surfaceHost',self.host)
        self.reference={'id':'package-'+'a'*24,'source_revision':'b'*64}
        self.js('exportReference = '+json.dumps(self.reference))
        self.addCleanup(self.close_scene)
        self.window.requestActivate();QTest.qWait(15)
        self.assertTrue(self.window.isActive())
    def close_scene(self):
        self.js('resetScope()')
        self.window.close();self.window.deleteLater();self.component.deleteLater()
        QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
        self.engine.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
        self.budget.check_budget()
    def js(self,source):
        expr=QQmlExpression(qmlContext(self.controller),self.controller,source)
        value=expr.evaluate()
        self.assertFalse(expr.hasError())
        return value[0] if isinstance(value,tuple) else value
    def request(self,mode='normal',stale=False):
        self.host.mode=mode
        self.assertTrue(self.js('runAction("transfer.export")'))
        self.assertEqual(self.js('picker.background'),self.agent_origin)
        if stale:self.js('exportReference = null')
        return self.js('acceptFolder('+json.dumps(QUrl.fromLocalFile(str(self.parent)).toString())+')')
    def verify_public(self,code,calls):
        actual=self.controller.property('startFailureCode')
        self.assertEqual(actual,code);self.assertEqual(self.host.calls,calls)
        self.assertIn(actual,PUBLIC_FAILURES)
        self.assertFalse(self.js('!!operation.kind'))
        public=self.js('JSON.stringify({code:startFailureCode,notice:notice,picker:picker,operation:operation})')
        self.assertFalse(PRIVATE_MARKER in public)
        self.assertFalse(any(PRIVATE_MARKER in m for m in self.messages))
        self.assertEqual(list(self.parent.iterdir()),[])
        self.observed.append({'test':self._testMethodName,'code':code,'backend_calls':calls})
    def test_stale_reference_has_zero_host_calls(self):
        self.assertFalse(self.request(stale=True))
        self.verify_public('PACKAGE_TRANSFER_SOURCE_STALE',0)
    def test_busy_has_one_host_call(self):
        self.assertFalse(self.request('PACKAGE_OPERATION_BUSY'))
        self.verify_public('PACKAGE_OPERATION_BUSY',1)
    def test_selection_invalid_has_one_host_call(self):
        self.assertFalse(self.request('PACKAGE_TRANSFER_SELECTION_INVALID'))
        self.verify_public('PACKAGE_TRANSFER_SELECTION_INVALID',1)
    def test_closed_has_one_host_call(self):
        self.assertFalse(self.request('PACKAGE_HOST_CLOSED'))
        self.verify_public('PACKAGE_HOST_CLOSED',1)
    def test_unavailable_has_one_host_call(self):
        self.assertFalse(self.request('PACKAGE_REQUEST_UNAVAILABLE'))
        self.verify_public('PACKAGE_REQUEST_UNAVAILABLE',1)
    def test_malformed_receipts_are_fixed_public_code(self):
        for mode in ('malformed-json','null','array','bad-receipt'):
            with self.subTest(mode=mode):
                self.assertFalse(self.request(mode))
                self.verify_public('PACKAGE_TRANSFER_RECEIPT_INVALID',self.host.calls)
    def test_untrusted_host_error_never_becomes_public_code(self):
        for mode in ('private-error','object-error'):
            with self.subTest(mode=mode):
                self.assertFalse(self.request(mode))
                self.verify_public('PACKAGE_REQUEST_UNAVAILABLE',self.host.calls)
    def test_thrown_private_diagnostic_never_becomes_notice_or_log(self):
        self.assertFalse(self.request('throws-private'))
        self.verify_public('PACKAGE_REQUEST_UNAVAILABLE',1)
    def test_success_and_scope_reset_clear_previous_failure_without_retry(self):
        self.assertFalse(self.request('PACKAGE_OPERATION_BUSY'))
        self.verify_public('PACKAGE_OPERATION_BUSY',1)
        self.host.mode='normal'
        self.assertTrue(self.js('runAction("transfer.export")'))
        self.assertEqual(self.controller.property('startFailureCode'),'')
        self.assertEqual(self.host.calls,1)
        self.assertTrue(self.js('acceptFolder('+json.dumps(self.parent.as_uri())+')'))
        self.assertEqual(self.host.calls,2)
        self.assertEqual(self.controller.property('startFailureCode'),'')
        self.assertTrue(self.js('operation.kind === "export" && operation.generation === 1'))
        self.js('contextEpoch += 1')
        self.assertEqual(self.controller.property('startFailureCode'),'')
        self.assertFalse(self.js('!!operation.kind'))
        self.assertEqual(list(self.parent.iterdir()),[])
    def test_published_uncertainty_notice_is_preserved(self):
        self.assertTrue(self.request())
        result={'result_kind':'export','request_generation':1,'error':'PACKAGE_TRANSFER_PUBLISHED_PACKAGE_UNVERIFIED'}
        self.assertTrue(self.js('acceptResult('+json.dumps(json.dumps(result))+')'))
        self.assertEqual(self.controller.property('notice'),'Filer kan ha publicerats. Granska destinationen före ett nytt försök.')
        self.assertEqual(self.host.calls,1)
    def test_immediate_published_uncertainty_never_claims_no_effect(self):
        self.assertFalse(self.request('PACKAGE_TRANSFER_PUBLISHED_PACKAGE_UNVERIFIED'))
        self.verify_public('PACKAGE_TRANSFER_PUBLISHED_PACKAGE_UNVERIFIED',1)
        self.assertIn('Filer kan ha publicerats',self.controller.property('notice'))


class AgentStartFailureTests(StartFailureTests):
    agent_origin=True


if __name__=='__main__':unittest.main()
