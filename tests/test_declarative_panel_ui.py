"""Bounded real Qt/CODE/save and stdin CLI; no Main, provider or external input."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))


class PanelIntegrationTests(unittest.TestCase):
    def setUp(self):
        from backend.test_artifact_budget import ArtifactBudget
        self.contexts=ExitStack();self.addCleanup(self.contexts.close)
        outer=self.contexts.enter_context(tempfile.TemporaryDirectory(prefix="gg-panels037-"))
        self.budget=self.contexts.enter_context(ArtifactBudget(Path(outer)))
        self.environment=dict(os.environ,QT_QPA_PLATFORM="offscreen",QT_QUICK_BACKEND="software",
            QT_QUICK_CONTROLS_STYLE="Basic",QML_DISABLE_DISK_CACHE="1",TEMP=str(self.budget.path),TMP=str(self.budget.path),
            XDG_CACHE_HOME=str(self.budget.path/"cache"),GG_DESKTOP_STATE_ROOT=str(self.budget.path/"state"),
            GG_RUNTIME_DIR=str(self.budget.path/"runtime"),GG_DATA_HOME=str(self.budget.path/"data"),
            LOCALAPPDATA=str(self.budget.path/"local"),APPDATA=str(self.budget.path/"roaming"))

    def worker(self,mode):
        result=subprocess.run([sys.executable,"-X","utf8","-X","faulthandler","-B",str(Path(__file__)),"--worker",mode,str(self.budget.path)],
            cwd=ROOT,env=self.environment,capture_output=True,text=True,timeout=30,
            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertIn("PANEL_"+mode.upper()+"_PASS",result.stdout)
        self.budget.check_budget()

    def test_real_qt_interactions_stream_draft_focus_selection_and_buffer_ack(self):self.worker("panel")
    def test_actual_code_toolbar_popup_owned_save_and_reopen(self):self.worker("workspace")
    def test_retained_saved_schema_qt_export_reopen_and_explicit_correction(self):self.worker("retention")
    def test_independent_slider_and_literal_qt_continue_while_dependent_result_is_retained(self):self.worker("locality")

    def test_existing_code_map_qt_navigation_and_dirty_buffer_guard_regression(self):
        script="""import faulthandler,sys,unittest
faulthandler.enable();faulthandler.dump_traceback_later(35,exit=True)
suite=unittest.defaultTestLoader.loadTestsFromName('tests.test_code_navigation.NavigationTests.test_real_qt_panel_worker_progress_open_and_dirty_buffer_guard')
result=unittest.TextTestRunner(verbosity=2).run(suite)
faulthandler.cancel_dump_traceback_later()
sys.exit(not result.wasSuccessful())
"""
        result=subprocess.run([sys.executable,'-X','utf8','-B','-c',script],cwd=ROOT,env=self.environment,
            capture_output=True,text=True,timeout=40,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.budget.check_budget()

    def test_stdin_cli_and_windows_forwarder_share_catalog_utf8_and_reject_full_byte_overflow(self):
        from backend import declarative_panel as p
        from tests.test_declarative_panel import example
        def cli(raw,forwarder=False):
            command=[str(ROOT/"gg-panel.cmd")] if forwarder else [sys.executable,"-X","utf8","-B",str(ROOT/"gg-panel")]
            result=subprocess.run(command,cwd=ROOT,env=self.environment,input=raw,capture_output=True,timeout=8,
                creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            self.assertEqual(result.returncode,0,result.stderr.decode("utf-8","replace"))
            return json.loads(result.stdout)
        self.assertEqual(cli(b'{"op":"catalog"}'),p.catalog())
        if os.name=="nt":self.assertEqual(cli(b'{"op":"catalog"}',True),p.catalog())
        doc=example();doc["title"]="Åäö · deklarerad panel"
        view=cli(json.dumps(dict(op="open",document=doc),ensure_ascii=False).encode())
        self.assertEqual(view["document"]["title"],doc["title"])
        self.assertEqual(view,p.command(dict(op="open",document=doc)))
        self.assertEqual(cli(b"\xff")["reason"],"PANEL_UTF8_REQUIRED")
        # A BOM plus a valid request followed by excess whitespace must not
        # hide a truncated stdin body behind the decoded character count.
        for raw in (b'{"op":"catalog"}'+b" "*p.MAX_BYTES,b"\xef\xbb\xbf"+b'{"op":"catalog"}'+b" "*p.MAX_BYTES,
                    b"x"*(p.MAX_BYTES-1)+"å".encode()+b"ignored"):
            self.assertEqual(cli(raw)["reason"],"PANEL_BYTE_LIMIT")


def qt_worker(mode,scratch):
    import ast
    import faulthandler
    import re
    import textwrap
    import time
    faulthandler.enable();faulthandler.dump_traceback_later(24,exit=True)
    from PySide6.QtCore import QObject,QUrl,QCoreApplication,QEvent,QPointF,Qt,Slot,Signal
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine,QQmlExpression,qmlContext
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest
    from backend.platform_files import secure_open,NOFOLLOW,CLOEXEC,NONBLOCK
    from tests.test_declarative_panel import example
    from backend import declarative_panel as p
    source=(ROOT/"backend/chat_surface_host.py").read_text(encoding="utf-8-sig")
    tree=ast.parse(source);methods={n.name:n for c in tree.body if isinstance(c,ast.ClassDef) for n in c.body if isinstance(n,ast.FunctionDef)}
    names=("panelCommand","saveScratchFile","readScratchFile")
    namespace=dict(QObject=QObject,Slot=Slot,os=os,Path=Path,secure_open=secure_open,NOFOLLOW=NOFOLLOW,CLOEXEC=CLOEXEC,NONBLOCK=NONBLOCK,
        SCRATCH_ROOT=scratch/"scratch",re=re)
    scratch_pattern=next(n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="_SCRATCH_NAME" for t in n.targets))
    exec(ast.get_source_segment(source,scratch_pattern),namespace)
    code="class Host(QObject):\n"+"\n".join(textwrap.indent("\n".join("@"+ast.get_source_segment(source,d) for d in methods[name].decorator_list)+"\n"+
        textwrap.dedent(ast.get_source_segment(source,methods[name])),"    ") for name in names)
    # Exact existing method bodies and decorators, without ChatSurfaceHost's
    # production constructor, IPC, providers or watchers.
    exec(code,namespace)
    class Host(namespace["Host"]):
        chatTerminalOutput=Signal(str,str)
        @Slot(str,result=bool)
        def startChatTerminal(self,identity):return False
        @Slot(result=str)
        def listSiteFiles(self):return "[]"
        @Slot(str)
        def watchLivePath(self,path):self.watched.append(path)
    app=QGuiApplication([]);host=Host();host._fs_suppress=set();host.watched=[]
    engine=QQmlApplicationEngine();engine.rootContext().setContextProperty("ownedPanelHost",host);warnings=[]
    engine.warnings.connect(lambda rows:warnings.extend(r.toString() for r in rows))
    imports='import QtQuick\nimport "'+QUrl.fromLocalFile(str(ROOT/"qml/components")).toString()+'" as GG\n'
    if mode=="workspace":body='GG.WorkspaceSurface {id:workspace;objectName:"ownedWorkspace";anchors.fill:parent;liveFeedbackEnabled:false}'
    else:body='''property string buffer:"";property string bufferId:"owned-buffer";property bool acceptBuffer:true;property bool writable:true
 GG.DeclarativePanel {anchors.fill:parent;surfaceHost:owner.surfaceHost;currentBufferText:owner.buffer;currentBufferId:owner.bufferId;bufferWritable:owner.writable
  commitBuffer:function(text,expected,id){if(!owner.acceptBuffer || owner.buffer!==expected || owner.bufferId!==id)return false;owner.buffer=text;return true}}
'''
    engine.loadData((imports+'Window {id:owner;width:1100;height:1400;visible:true;property var surfaceHost:ownedPanelHost;'+body+'}').encode(),
        QUrl.fromLocalFile(str(scratch/"OwnedPanel.qml")))
    def pump():QTest.qWait(20);app.processEvents()
    def js(obj,code):
        call=QQmlExpression(qmlContext(obj),obj,code);result=call.evaluate()
        assert not call.hasError(),call.error().toString()
        value=result[0] if isinstance(result,tuple) else result
        return value.toVariant() if hasattr(value,"toVariant") else value
    def data(obj):return json.loads(js(obj,"JSON.stringify(view)"))
    def items():
        pending=[window.contentItem()];seen=set();found=[]
        while pending:
            item=pending.pop()
            if id(item) in seen:continue
            seen.add(id(item));found.append(item);pending.extend(item.childItems())
            assert len(seen)<16000
        return found
    def child(name):
        value=next((x for x in items() if x.objectName()==name),None)
        assert value is not None,"Missing "+name
        return value
    def click(item,x=None,y=None):
        pos=item.mapToScene(QPointF(item.width()/2 if x is None else x,item.height()/2 if y is None else y))
        QTest.mouseClick(window,Qt.LeftButton,Qt.NoModifier,pos.toPoint());pump()
    def op(panel,op,extra):return js(panel,'operation('+json.dumps(op)+','+json.dumps(extra)+')')
    try:
        assert engine.rootObjects(),warnings
        window=engine.rootObjects()[0];window.requestActivate();pump()
        if mode=="workspace":
            workspace=child("ownedWorkspace")
            assert js(workspace,"spawnHostInstance()")
            pump()
            assert js(workspace,'applyChatCodeToCurrent('+json.dumps(json.dumps(example()))+')')
            pump();editor=child("workspaceCodeEditor")
            toolbar=child("workspacePanelButton")
            assert editor.mapToScene(QPointF()).y()>toolbar.mapToScene(QPointF()).y()+toolbar.height(),"CODE toolbar overlaps editor"
            click(toolbar);panel=child("declarativePanel")
            assert data(panel).get("status")=="READY",(data(panel),panel.property("notice"),workspace.property("editorText")[:120])
            assert op(panel,"input",dict(component_id="range",field="value",value=8))
            click(child("panelToBuffer"));saved=json.loads(workspace.property("editorText"))
            assert saved["state"]["range"]["value"]==8
            assert saved["last_results"]["total"]==16
            # Use the actual existing CODE save path, then its actual reopen.
            assert js(workspace,'saveScratchAs("declared-panel.json")')
            path=scratch/"scratch/declared-panel.json"
            assert json.loads(path.read_text(encoding="utf-8"))==saved
            click(child("workspacePanelClose"))
            assert js(workspace,"saveScratchBuffer()")
            js(workspace,"openScratchBuffer()");pump()
            click(child("workspacePanelButton"));panel=child("declarativePanel")
            assert js(panel,"loadBuffer(currentBufferText)")
            reopened=data(panel)
            assert reopened["document"]==saved and not reopened["stale"]
            original_text=workspace.property("editorText");panel_base=panel.property("baseText")
            editor.setProperty("text",original_text+" ");pump()
            assert not js(panel,"proposeBuffer()")
            assert panel.property("baseText")==panel_base
            assert workspace.property("editorText")==original_text+" "
            js(panel,"loadBuffer(currentBufferText)")
            workspace.setProperty("vaultDocument",dict(editable=False));pump()
            assert not js(panel,"proposeBuffer()")
            assert workspace.property("editorText")==original_text+" "
            js(workspace,"vaultDocument=null")
            workspace.setProperty("engineTarget","GPT_TUI");pump()
            assert data(panel)["document"]==reopened["document"]
            workspace.setProperty("engineTarget","GROK_TUI");pump()
            assert data(panel)["document"]["last_results"]["total"]==16
        elif mode=="locality":
            panel=child('declarativePanel');document=example()
            document['components'].append(dict(id='independent',kind='RESULT',label='Independent local slider',expression=dict(fn='MUL',args=[dict(field='range.value'),dict(literal=2)])))
            view=p.command(dict(op='open',document=document))
            view=p.command(dict(op='input',document=view['document'],expected_revision=view['revision'],component_id='form',field='factor',value=9))
            saved=p.command(dict(op='export',document=view['document'],expected_revision=view['revision']))
            edited=json.loads(saved['json']);edited['components'][0]['fields'][0]['max']=5
            window.setProperty('buffer',json.dumps(edited));assert js(panel,'loadBuffer(currentBufferText)');pump()
            assert child('panelField_form_factor').property('text')=='9'
            assert child('panelResult_total').property('text')=='27'
            assert child('panelResult_independent').property('text')=='6'
            slider=child('panelSlider_range');slider.forceActiveFocus(Qt.OtherFocusReason)
            QTest.keyClick(window,Qt.Key_Right);QTest.keyClick(window,Qt.Key_Right);pump()
            assert data(panel)['document']['state']['range']['value']==5
            assert child('panelResult_independent').property('text')=='10'
            assert child('panelResult_total').property('text')=='27'
            assert data(panel)['document']['state']['form']['factor']==9
            assert op(panel,'update',dict(sequence=1,patch=dict(components=[dict(id='newliteral',kind='RESULT',label='New independent literal',expression=dict(literal=7))])));pump()
            assert child('panelResult_newliteral').property('text')=='7'
            rows={c['id']:c for c in data(panel)['components']}
            assert rows['independent']['status']=='CURRENT' and rows['newliteral']['status']=='CURRENT'
            assert rows['total']['status']=='ERROR_RETAINED' and rows['total']['read_only']
            assert js(panel,'proposeBuffer()')
            path=scratch/'locality.json';path.write_text(window.property('buffer'),encoding='utf-8')
            stored=json.loads(path.read_text(encoding='utf-8'))
            assert stored['state']['form']['factor']==9 and stored['last_results']['total']==27
            assert stored['last_results']['independent']==10 and stored['saved_binding']==saved['document']['saved_binding']
            assert js(panel,'loadBuffer(currentBufferText)');pump()
            factor=child('panelField_form_factor');click(factor)
            QTest.keyClick(window,Qt.Key_A,Qt.ControlModifier);QTest.keyClick(window,Qt.Key_4);QTest.keyClick(window,Qt.Key_Return);pump()
            assert child('panelResult_total').property('text')=='20'
            assert child('panelResult_independent').property('text')=='10'
            assert data(panel)['document']['state']['form']==dict(factor=4,name='Original',enabled=True)
            assert js(panel,'proposeBuffer()') and not data(panel)['stale']
        elif mode=="retention":
            panel=child('declarativePanel')
            view=p.command(dict(op='open',document=example()))
            for component,field,value in (('form','factor',9),('form','name','Keep original'),('table','selected_id','two')):
                view=p.command(dict(op='input',document=view['document'],expected_revision=view['revision'],component_id=component,field=field,value=value))
            saved=p.command(dict(op='export',document=view['document'],expected_revision=view['revision']))
            original=saved['document'];document=json.loads(saved['json']);document['components'][0]['fields'][0]['max']=5
            window.setProperty('buffer',json.dumps(document))
            assert js(panel,'loadBuffer(currentBufferText)');pump()
            current=data(panel)
            assert current['stale'] and current['read_only']
            assert current['document']['state']==original['state'] and current['document']['last_results']==original['last_results']
            assert child('panelField_form_factor').property('text')=='9'
            assert child('panelResult_total').property('text')=='27'
            assert 'BEVARAT' in panel.property('notice')
            assert '"factor":9' in child('panelRetainedState_form').property('text')
            assert js(panel,'proposeBuffer()')
            preserved=json.loads(window.property('buffer'))
            assert preserved['state']==original['state'] and preserved['last_results']==original['last_results']
            assert preserved['saved_binding']==original['saved_binding']
            path=scratch/'retained-panel.json';path.write_text(window.property('buffer'),encoding='utf-8')
            window.setProperty('buffer',path.read_text(encoding='utf-8'))
            assert js(panel,'loadBuffer(currentBufferText)');pump()
            assert data(panel)['stale'] and data(panel)['read_only']
            assert child('panelResult_total').property('text')=='27'
            assert op(panel,'update',dict(sequence=1,patch=dict(components=[dict(id='form',kind='SLIDER',label='Rejected kind',min=0,max=20,step=1,default=1)])));pump()
            assert data(panel)['document']['components'][0]['kind']=='FORM'
            assert data(panel)['document']['state']==original['state']
            assert child('panelField_form_factor').property('text')=='9'
            name=child('panelField_form_name');click(name)
            QTest.keyClick(window,Qt.Key_A,Qt.ControlModifier);QTest.keyClick(window,Qt.Key_N);QTest.keyClick(window,Qt.Key_Return);pump()
            assert data(panel)['document']['state']['form']['name']=='n'
            assert data(panel)['document']['state']['form']['factor']==9
            assert data(panel)['document']['last_results']==original['last_results']
            factor=child('panelField_form_factor');click(factor)
            QTest.keyClick(window,Qt.Key_A,Qt.ControlModifier);QTest.keyClick(window,Qt.Key_4);QTest.keyClick(window,Qt.Key_Return);pump()
            corrected=data(panel)
            assert not corrected['read_only'] and child('panelResult_total').property('text')=='12'
            assert corrected['document']['state']['form']==dict(factor=4,name='n',enabled=True)
            assert corrected['document']['state']['table']==original['state']['table']
            assert corrected['document']['state']['range']==original['state']['range']
            assert js(panel,'proposeBuffer()')
            assert not data(panel)['stale']
            assert js(panel,'loadBuffer(currentBufferText)');pump()
            assert data(panel)['document']['last_results']['total']==12 and not data(panel)['read_only']
        else:
            panel=child("declarativePanel");document=example()
            document['components'][0]['fields'].append(dict(id='mode',label='Mode',type='CHOICE',choices=['A','B'],default='A'))
            window.setProperty("buffer",json.dumps(document))
            assert js(panel,"loadBuffer(currentBufferText)");pump()
            assert child("panelResult_total").property("text")=="6"
            factor=child("panelField_form_factor");click(factor)
            QTest.keyClick(window,Qt.Key_A,Qt.ControlModifier);QTest.keyClick(window,Qt.Key_9);QTest.keyClick(window,Qt.Key_Return);pump()
            assert data(panel)["document"]["state"]["form"]["factor"]==9
            assert child("panelResult_total").property("text")=="27"
            click(child('panelCheck_form_enabled'))
            assert data(panel)['document']['state']['form']['enabled'] is False
            choice=child('panelChoice_form_mode');choice.forceActiveFocus(Qt.OtherFocusReason)
            QTest.keyClick(window,Qt.Key_Down);pump()
            assert data(panel)['document']['state']['form']['mode']=='B'
            slider=child('panelSlider_range');click(slider,slider.width()*.75,slider.height()/2)
            state=data(panel)['document']['state']
            self_result=str(state['range']['value']*state['form']['factor'])
            assert child('panelResult_total').property('text')==self_result
            last_good=child('panelResult_total').property('text')
            click(child("panelRow_table_two"))
            assert data(panel)["document"]["state"]["table"]["selected_id"]=="two"
            assert '"id":"two"' in child("panelDetail_table").property("text")
            coordinate=child('panelMap_map')
            assert coordinate.property('available') and coordinate.width()>100
            point=json.loads(js(coordinate,'JSON.stringify(point(rows[0]))'))
            click(coordinate,point['x'],point['y'])
            assert data(panel)['document']['state']['map']['selected_id']=='one'
            assert '"id":"one"' in child('panelDetail_map').property('text')
            name=child("panelField_form_name");click(name)
            QTest.keyClick(window,Qt.Key_A,Qt.ControlModifier);QTest.keyClick(window,Qt.Key_D);QTest.keyClick(window,Qt.Key_R);pump()
            draft=name.property("text");assert draft=="dr" and name.hasActiveFocus(),(draft,name.hasActiveFocus())
            QTest.keyClick(window,Qt.Key_Left,Qt.ShiftModifier);pump()
            cursor=(name.property('cursorPosition'),name.property('selectionStart'),name.property('selectionEnd'))
            fields=list(reversed(document["components"][0]["fields"]))
            patch=dict(components=[dict(id="form",kind="FORM",label="Reordered",fields=fields),
                dict(id="total",kind="RESULT",label="Local error",expression=dict(fn="DIV",args=[dict(literal=1),dict(literal=0)]))])
            assert op(panel,"update",dict(sequence=1,patch=patch));pump()
            assert child("panelField_form_name") is name
            assert name.property("text")==draft and name.hasActiveFocus()
            assert (name.property('cursorPosition'),name.property('selectionStart'),name.property('selectionEnd'))==cursor
            assert child("panelResult_total").property("text")==last_good
            revision=data(panel)["revision"]
            assert op(panel,"update",dict(sequence=1,patch=patch))
            assert data(panel)["revision"]==revision
            assert not js(panel,'fragment("{")')
            source=example()["source"];source["data"]["points"].reverse()
            assert op(panel,"update",dict(sequence=2,patch=dict(source=source)));pump()
            assert name.hasActiveFocus() and name.property("text")==draft
            assert data(panel)["document"]["state"]["table"]["selected_id"]=="two"
            assert '"id":"two"' in child("panelDetail_table").property("text")
            assert op(panel,'update',dict(sequence=3,patch=dict(components=[dict(id='inert',kind='WebEngineView',label="<img src='https://invalid'>",url='https://invalid')])));pump()
            reserve=next(c for c in data(panel)['components'] if c['id']=='inert')
            assert reserve['kind']=='UNSUPPORTED' and reserve['status']=='ERROR_RETAINED'
            assert 'url' not in reserve and name.hasActiveFocus() and name.property('text')==draft
            window.setProperty("acceptBuffer",False);base=panel.property("baseText");before=data(panel)["document"]
            assert not js(panel,"proposeBuffer()")
            assert panel.property("baseText")==base and data(panel)["document"]==before
            window.setProperty("acceptBuffer",True);window.setProperty("writable",False)
            assert not js(panel,"proposeBuffer()")
            window.setProperty("writable",True);window.setProperty("bufferId","different-buffer")
            assert not js(panel,"proposeBuffer()")
            window.setProperty("bufferId","owned-buffer")
            assert js(panel,"proposeBuffer()")
            exported=json.loads(window.property("buffer"))
            assert exported["source"]["data"]["points"][0]["id"]=="two"
            assert exported["state"]["table"]["selected_id"]=="two"
        assert not warnings,warnings
        print("PANEL_"+mode.upper()+"_PASS")
    finally:
        for root in engine.rootObjects():root.close();root.deleteLater()
        engine.deleteLater();host.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete);app.processEvents()
        faulthandler.cancel_dump_traceback_later()


if __name__=="__main__":
    if sys.argv[1:2]==["--worker"]:qt_worker(sys.argv[2],Path(sys.argv[3]))
    else:unittest.main()
