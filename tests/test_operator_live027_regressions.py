"""Own offscreen real-host diagnostics for reported027 picker events."""
from pathlib import Path
import json,time,unittest
from unittest.mock import patch
from tests import test_knowledge_picker_walk as known
from PySide6.QtCore import QCoreApplication,QUrl,QPointF,QMetaObject,Slot,Qt
from PySide6.QtGui import QKeyEvent
from backend import application_paths
ROWS=[]
class ResearchHost(known.fixture.Host):
    @Slot(str,result=str)
    def researchCommand(self,raw):
        value=json.loads(raw);self.__dict__.setdefault('research_requests',[]).append(value)
        return json.dumps({'status':'INSPECTED' if value['op']=='lab_inspect' else 'IMPORTED' if value['op']=='lab_import' else 'READY','engines':[],'summary':'Owned test bridge'})
class OperatorLiveTests(known.PickerWalkTests):
    def setUp(self):
        self._research_file_ready=False
        with patch.object(known.fixture,'Host',ResearchHost):super().setUp()
    def create(self,source,url):
        # Populate the owned component directory before Qt indexes its types.
        folder=self.path/'app/qml/components'
        if folder.is_dir() and not self._research_file_ready:
            reverse_source=(known.fixture.SOURCE/'qml/components/ResearchReverseSurface.qml').read_text(encoding='utf-8')
            dependencies=QUrl.fromLocalFile(str(known.fixture.ROOT/'qml/components')).toString()
            reverse_source=reverse_source.replace('import "." as RuntimeTheme','import "'+dependencies+'" as RuntimeTheme',1).replace('import QtQuick\n','import QtQuick\nimport "'+dependencies+'"\n',1)
            (folder/'ResearchReverseSurface.qml').write_text(reverse_source,encoding='utf-8');self._research_file_ready=True
        return super().create(source,url)
    def test_real_click_then_repeated_navigation_and_space(self):
        for p in self.files:p.unlink()
        for name in ('01 Räkor.png','02 scan.pdf','03 blank.png'):(self.selection_dir/name).write_text('Owned selector fixture.',encoding='utf-8')
        self.dense();scope=self.bound();view=self.owner.findChild(known.QObject,'knowledgePickerFileList');self.wait(lambda:view.property('count')==3)
        pending=[view];row=None
        while pending:
            item=pending.pop()
            if item.objectName()=='knowledgePickerRow' and item.property('index')==0:row=item;break
            pending.extend(item.childItems())
        self.assertIsNotNone(row);point=row.mapToItem(self.main.contentItem(),QPointF(row.width()/2,row.height()/2));self.host._desk_send_click(round(point.x()),round(point.y()),'left');self.host._desk_release_dialog()
        def state(label):return {'key':label,'current':view.property('currentIndex'),'selected':[QUrl(x).fileName() for x in self.selected()]}
        steps=[state('actual host row0 CLICK')];events=[];original=QCoreApplication.sendEvent
        def dispatch(receiver,event):
            if not isinstance(event,QKeyEvent):return original(receiver,event)
            before=view.property('currentIndex');before_selection=self.selected();result=original(receiver,event)
            events.append({'receiver':receiver.objectName(),'type':int(event.type()),'key':event.key(),'accepted':event.isAccepted(),'before_index':before,'after_index':view.property('currentIndex'),'before_count':len(before_selection),'after_count':len(self.selected())})
            return result
        with patch.object(QCoreApplication,'sendEvent',dispatch):
            for key in ('Ctrl+ArrowDown','Ctrl+ArrowDown','Space','Space','Ctrl+ArrowDown','Space'):
                started=time.monotonic();result=self.run_owned('KEY',text=key);record=state(key);record['result']=result['reason_code'];record['seconds']=round(time.monotonic()-started,4);steps.append(record)
        ROWS.append({'case':'actual_host_click_navigation_repeat_space','steps':steps,'events':events})
        self.assertEqual(steps[3]['selected'],['01 Räkor.png','03 blank.png'])
        self.assertEqual(steps[4]['selected'],['01 Räkor.png'])
    def test_real_named_type_cost(self):
        self.dense();self.bound();self.host._desk_release_dialog();self.assertEqual(self.run_owned('KEY',text='Ctrl+L')['reason_code'],'KEYED')
        original=self.host._desk_dialog_window;count=0
        def measured(*args,**kwargs):
            nonlocal count
            count+=1;return original(*args,**kwargs)
        with patch.object(self.host,'_desk_dialog_window',measured):
            started=time.monotonic();result=self.run_owned('TYPE',name='knowledgePickerLocation',text='x'*60);seconds=time.monotonic()-started
        ROWS.append({'case':'actual_host_type60_dense650','result':result['reason_code'],'seconds':round(seconds,4),'full_scene_revalidations':count,'chars':60,'timer_scope':'manual actual ticks; excludes scheduled28ms waits'})
        self.assertEqual(result['reason_code'],'TYPED')
        self.assertLess(count,900,'Full discovery is repeated within the same synchronous pre-event phase')
    def test_timer_driven_real_click_navigation_and_space(self):
        original=self.run_owned;self.host._desk_timer.timeout.connect(self.host._desk_tick)
        def timed(action,during=None,**fields):
            command=self.command(action,**fields)
            for name in (known.operator.ACTIVE_NAME,known.operator.RESULT_NAME):(self.operator_root/name).unlink(missing_ok=True)
            known.operator._write_exclusive(self.operator_root/known.operator.ACTIVE_NAME,known.operator._canonical(command))
            try:self.host._desk_start(command)
            except Exception as error:self.host._desk_finish(command,ok=False,**self.host._desk_failure_fields(error,'COMMAND_START'))
            if during:during()
            end=time.monotonic()+15
            while self.host._desk_job is not None and time.monotonic()<end:self.app.processEvents();known.fixture.QTest.qWait(5)
            self.assertIsNone(self.host._desk_job)
            return json.loads((self.operator_root/known.operator.RESULT_NAME).read_text(encoding='utf-8'))
        self.run_owned=timed
        try:self.test_real_click_then_repeated_navigation_and_space();ROWS[-1]['case']='timer_driven_real_host_click_navigation_repeat_space'
        finally:self.run_owned=original
    def reverse(self):
        from PySide6.QtCore import QObject
        source=(known.fixture.SOURCE/'qml/components/ResearchReverseSurface.qml').read_text(encoding='utf-8')
        dependencies=QUrl.fromLocalFile(str(known.fixture.ROOT/'qml/components')).toString()
        source=source.replace('import "." as RuntimeTheme','import "'+dependencies+'" as RuntimeTheme',1).replace('import QtQuick\n','import QtQuick\nimport "'+dependencies+'"\n',1)
        path=application_paths.PROJECT_ROOT/'qml/components/ResearchReverseSurface.qml';path.write_text(source,encoding='utf-8')
        root=self.create('import QtQuick\nimport "'+QUrl.fromLocalFile(str(path.parent)).toString()+'" as Owned\nOwned.ResearchReverseSurface{}',QUrl.fromLocalFile(str(path.parent.parent/'reverse-shell.qml')))
        root.setParent(self.main);root.setParentItem(self.main.contentItem());root.setWidth(1100);root.setHeight(780);root.setProperty('surfaceHost',self.host);self.extra.append(root)
        return root
    def bind_research(self,owner):
        QMetaObject.invokeMethod(owner,'open');self.wait(lambda:owner.property('visible'));known.fixture.QTest.qWait(45)
        command=known.operator.validate_command(dict(schema=known.operator.SCHEMA_DIALOG_NAVIGATION_COMMAND,command_id='deskop-owned-research027',action='KEY',text='Ctrl+L',window_title=owner.property('title')))
        self.host._desk_bind_dialog(command);return self.host._desk_popup_bound_scope()
    def test_research_exact_file_and_report_dialogs_stay_in_same_scene_and_accept_owned_path(self):
        root=self.reverse();windows=tuple(self.app.topLevelWindows());focus=self.app.focusWindow()
        for object_name,filename,operation in [('researchArtifactDialog','owned.bin','lab_inspect'),('researchReportDialog','owned.json','lab_import')]:
            path=self.selection_dir/filename;path.write_text('{}',encoding='utf-8');owner=root.findChild(known.QObject,object_name)
            owner.setProperty('currentFolder',QUrl.fromLocalFile(str(self.selection_dir)));scope=self.bind_research(owner)
            self.assertIs(scope['main'],self.main);self.assertIs(scope['owner'],owner);self.assertIsNone(self.app.modalWindow())
            self.host._desk_send_key('Ctrl+L');self.host._desk_send_key('Ctrl+A');self.host._desk_send_key('Backspace')
            for character in str(path):self.host._desk_send_char(character)
            self.host._desk_send_key('Enter');self.wait(lambda:not owner.property('visible'));self.host._desk_release_dialog()
            self.assertEqual(tuple(self.app.topLevelWindows()),windows);self.assertIs(self.app.focusWindow(),focus)
            requests=[v for v in self.host.research_requests if v['op']==operation];self.assertTrue(requests)
            self.assertEqual(Path(QUrl(requests[-1]['payload']['path']).toLocalFile()),path)
        ROWS.append({'case':'ResearchFileDialogs','actualQt':'same scene/no extra top window/no focus change; hosttyped accepted exact owned file and report path','analysis_bridge':'bounded owned response only; no provider'})
    def test_research_folder_and_private_foreign_owner_guards(self):
        root=self.reverse();owner=root.findChild(known.QObject,'researchProjectDialog');owner.setProperty('currentFolder',QUrl.fromLocalFile(str(self.selection_dir)))
        scope=self.bind_research(owner);self.assertIs(scope['main'],self.main)
        owner.setProperty('privateSensitive',True)
        with self.assertRaises(RuntimeError):self.host._desk_check_binding()
        owner.setProperty('privateSensitive',False);owner.setProperty('parentWindow',self.foreign)
        with self.assertRaises(RuntimeError):self.host._desk_check_binding()
        owner.setProperty('parentWindow',self.main);QMetaObject.invokeMethod(owner,'close');self.host._desk_release_dialog()
def load_tests(loader,tests,pattern):return unittest.TestSuite(OperatorLiveTests(name) for name in sorted(OperatorLiveTests.__dict__) if name.startswith('test_'))
