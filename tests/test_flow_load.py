"""Bounded real CPU child, ordinary Qt/CLI controls and owned process cleanup."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

from backend.flow_runtime import FlowRuntime
from tests import test_flow_handoff as handoff_tests
from tests.test_flow_handoff import contract,response

ROOT=Path(__file__).resolve().parents[1]
LIMITS=dict(case_seconds=20,qt_gap_seconds=.25,status_seconds=.25,cli_seconds=3,terminal_seconds=3,
    minimum_cpu_seconds=.1,minimum_pulses=20)


class FlowLoadTests(unittest.TestCase):
    def setUp(self):
        self.fixture=handoff_tests.FlowHandoffTests('runTest');self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)
        self.service=self.fixture.service;self.store=self.fixture.store;self.budget=self.fixture.budget
        self.owned=[];self.deadline=time.monotonic()+LIMITS['case_seconds']

    def wait(self,predicate,timeout=5):
        end=min(self.deadline,time.monotonic()+timeout)
        while time.monotonic()<end:
            value=predicate()
            if value:return value
            (self.pump() if hasattr(self,'pump') else self.app.processEvents());time.sleep(.002)
        self.fail('Owned load condition exceeded its fixed bound')

    def run_case(self,missing_source):
        import psutil
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen');os.environ.setdefault('QT_QUICK_CONTROLS_STYLE','Basic');os.environ['QML_DISABLE_DISK_CACHE']='1'
        from PySide6.QtCore import QObject,QUrl,QCoreApplication,QEvent,QTimer,Signal,Slot
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtQml import QQmlEngine,QQmlComponent
        from PySide6.QtQuick import QQuickItem
        from backend.chat_surface_host import ChatSurfaceHost
        from backend.flow_ui_bridge import FlowUiBridge
        from backend.flow_operator import FlowOperatorServer
        from backend.flow_providers import _run_isolated,_environment
        from backend.platform_support import host_environment
        self.app=QGuiApplication.instance() or QGuiApplication([])
        f=self.fixture;first=contract(f.sources);second=contract(kind='NOTE')
        self.service.import_plan(dict(request='Owned bounded CPU load and stop',jobs=[
            dict(key='safe',prompt='Save last safe source-bound checkpoint',handoff_contract=first),
            dict(key='cpu',prompt='Owned synthetic CPU stage only',depends_on=['safe'],handoff_contract=second,
                role_contract=dict(schema='gg.flow-role-contract.v1',mode='CANDIDATE_WRITER',input_files=[],output_files=['partial.md','unfinished.md']))]))
        run=self.service._selected;self.service._prepare_run(run)
        server=FlowOperatorServer(self.budget.path/'load-endpoint')
        self.addCleanup(server.close)
        self.store.bind_scope(run,dict(self.store.run(run)['scope'],operator_client=server.client_id))
        pidfile=self.budget.path/'owned-cpu-pids.json';outer=self
        cpu="import hashlib,time; deadline=time.monotonic()+15; value=b'owned-cpu';\nwhile time.monotonic()<deadline: value=hashlib.sha256(value*4).digest()"
        program=("import json,os,subprocess,sys\n"
            "child=subprocess.Popen([sys.executable,'-X','utf8','-B','-c',sys.argv[2]])\n"
            "with open(sys.argv[1],'x',encoding='utf-8') as stream: json.dump([os.getpid(),child.pid,os.getppid()],stream);stream.flush();os.fsync(stream.fileno())\n"
            "child.wait()\n")
        class CpuFixture:
            def execute(provider,job,cancelled=None):
                packet=job['_native_role_inputs'];handoff=job['_native_handoff']
                with tempfile.TemporaryDirectory(prefix='gg-flow-owned-cpu-',dir=outer.budget.path) as directory:
                    scratch=Path(directory)
                    with packet.bound(scratch/'packet'):
                        if job['key']=='safe':
                            packet.completion='COMPLETED'
                            return dict(ok=True,output=response(handoff.context,'Last safe accepted checkpoint'))
                        outer.assertEqual(job['key'],'cpu','Nothing after the CPU stage may execute')
                        packet.write_candidate('partial.md','Partial proposal before CPU stop')
                        packet.completion='STOPPED'
                        home=scratch/'empty-home';home.mkdir()
                        code,out,err,trigger=_run_isolated([sys.executable,'-X','utf8','-B','-c',program,str(pidfile),cpu],
                            cwd=scratch,env=_environment(home,scratch),timeout=8,max_output_bytes=4096,
                            cancelled=cancelled,scratch=scratch)
                        outer.assertEqual(out,b'');outer.assertEqual(err,b'')
                        return dict(ok=False,error=trigger if trigger!='NONE' else 'UNEXPECTED_CPU_FINISH',retryable=False)
        runtime=FlowRuntime(self.store,{'codex':CpuFixture()},lambda current:True,
            capacity_probe=lambda path,active,maximum:(maximum,'OWNED_CPU_CAPACITY'))
        self.addCleanup(runtime.close)
        self.service.runtime.close();self.service.runtime=runtime
        self.service._allowed=lambda current:runtime._allowed(current)
        class Host(QObject):
            flowTuiChanged=Signal(str)
            @Slot(result=str)
            def flowTuiStatus(host):return ChatSurfaceHost.flowTuiStatus(host)
            @Slot(result=str)
            def flowTuiPause(host):return ChatSurfaceHost.flowTuiPause(host)
            @Slot(result=str)
            def flowTuiStop(host):return ChatSurfaceHost.flowTuiStop(host)
            @Slot(str,result=str)
            def flowTuiJobDetail(host,job_id):return ChatSurfaceHost.flowTuiJobDetail(host,job_id)
        host=Host();host._flow_operator=server;host._record_settings_flow_detail=lambda *args:None
        bridge=FlowUiBridge(host,host.flowTuiChanged.emit,factory=lambda:self.service)
        self.addCleanup(bridge.close)
        host._flow_ui_bridge=lambda:bridge
        engine=QQmlEngine();name='AgentFlowSurface.qml' if missing_source else 'FlowTuiHole.qml'
        component=QQmlComponent(engine,QUrl.fromLocalFile(str(ROOT/'qml/components'/name)))
        self.assertTrue(component.isReady(),[row.toString() for row in component.errors()])
        item=component.createWithInitialProperties(dict(width=1000,height=800,surfaceHost=host));self.assertIsNotNone(item)
        flow=item if name=='FlowTuiHole.qml' else item.findChild(QObject,'flowTuiHost');self.assertIsNotNone(flow)
        def transcript_nodes():
            found=[];pending=[flow]
            while pending:
                current=pending.pop()
                if current.objectName()=='flowTranscriptNode':found.append(current)
                if isinstance(current,QQuickItem):pending.extend(current.childItems())
            return found
        pulses=[];timer=QTimer(host);timer.setInterval(10);timer.timeout.connect(lambda:pulses.append(time.monotonic()))
        cli_times=[];launch_times=[];status_times=[];terminal_time=None;cpu_seconds=None
        spans={}
        def timed(name,call):
            before=time.monotonic()
            try:return call()
            finally:spans[name]=max(spans.get(name,0),time.monotonic()-before)
        self.pump=lambda:timed('qt_pump',self.app.processEvents)
        native_status=self.service.status
        self.service.status=lambda *args,**kwargs:timed('service_status',lambda:native_status(*args,**kwargs))
        native_command=self.service.assistant_command
        self.service.assistant_command=lambda *args,**kwargs:timed('service_command_'+args[0],lambda:native_command(*args,**kwargs))
        native_control=self.store.control
        self.store.control=lambda *args,**kwargs:timed('store_control_'+args[1],lambda:native_control(*args,**kwargs))
        native_cancel=runtime.cancel
        runtime.cancel=lambda *args,**kwargs:timed('runtime_cancel',lambda:native_cancel(*args,**kwargs))
        native_publish=bridge._publish
        bridge._publish=lambda *args,**kwargs:timed('bridge_publish',lambda:native_publish(*args,**kwargs))
        native_notify=bridge._notify;notify_sizes=[];notify_spans=[];teardown_spans=[]
        def notify(raw):
            notify_sizes.append(len(raw.encode('utf-8')))
            before=time.monotonic()
            try:return timed('bridge_notify',lambda:native_notify(raw))
            finally:notify_spans.append((before,time.monotonic()))
        bridge._notify=notify
        from unittest.mock import patch
        from backend import platform_process
        native_terminate=platform_process.terminate_process_tree
        def terminate(pid,**kwargs):
            before=time.monotonic();cpu_before=time.thread_time()
            try:return native_terminate(pid,**kwargs)
            finally:teardown_spans.append((before,time.monotonic(),time.thread_time()-cpu_before))
        teardown_patch=patch.object(platform_process,'terminate_process_tree',terminate);teardown_patch.start();self.addCleanup(teardown_patch.stop)
        sql_steps=[]
        server._db.set_trace_callback(lambda statement:sql_steps.append((statement.split()[0],time.monotonic())))
        env=host_environment(dict(os.environ));env.update(server.endpoint_environment());env['GG_DESKTOP_STATE_ROOT']=str(self.budget.path/'empty-state')
        def cli(action):
            started=time.monotonic()
            process=None;launcher=ThreadPoolExecutor(max_workers=1,thread_name_prefix='gg-owned-cli-launch')
            def spawn():
                before=time.monotonic()
                child=subprocess.Popen([sys.executable,'-X','utf8','-B',str(ROOT/'gg-flow'),'--timeout','2',action,run],
                    cwd=ROOT,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                    creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                return child,time.monotonic()-before
            launch=launcher.submit(spawn)
            try:
                end=min(self.deadline,started+LIMITS['cli_seconds'])
                # The CLI is an external actor. Its OS process creation must
                # not block the very Qt thread whose responsiveness we measure.
                while not launch.done() and time.monotonic()<end:
                    self.pump();time.sleep(.002)
                self.assertTrue(launch.done(),'Owned external CLI launch exceeded its fixed bound')
                process,elapsed=launch.result();launch_times.append(elapsed)
                while time.monotonic()<end:
                    timed('operator_drain',lambda:server.drain(lambda action,payload,expected:timed('native_action_'+action,lambda:ChatSurfaceHost._flow_operator_action(host,action,payload,expected))))
                    self.pump()
                    try:out,err=timed('communicate',lambda:process.communicate(timeout=.01));break
                    except subprocess.TimeoutExpired:pass
                else:self.fail('Ordinary CLI control exceeded fixed3s bound')
                elapsed=time.monotonic()-started;cli_times.append(elapsed)
                self.assertLess(elapsed,LIMITS['cli_seconds']);self.assertEqual(process.returncode,0,err.decode('utf-8','replace'))
                return json.loads(out)
            finally:
                if process is None:process,_=launch.result(timeout=3)
                if process.poll() is None:process.terminate();process.communicate(timeout=2)
                launcher.shutdown(wait=True,cancel_futures=True)
        try:
            self.service.start();self.wait(pidfile.is_file)
            pids=json.loads(pidfile.read_text(encoding='utf-8'));self.assertEqual(len(pids),3)
            self.owned=[psutil.Process(pid) for pid in pids]
            self.assertTrue(all(process.is_running() for process in self.owned))
            cpu_process=self.owned[1]
            def cpu_tree():
                tree=[cpu_process,*cpu_process.children(recursive=True)]
                for process in tree:
                    if all(process.pid!=prior.pid for prior in self.owned):self.owned.append(process)
                return tree
            def warm():
                values=[process.cpu_times() for process in cpu_tree()]
                return sum(value.user+value.system for value in values)>=.02
            self.wait(warm)
            before={process.pid:process.cpu_times() for process in cpu_tree()}
            base_cpu=sum(value.user+value.system for value in before.values())
            timer.start();started=time.monotonic()
            while time.monotonic()-started<.6:
                self.assertLess(time.monotonic(),self.deadline)
                tick=time.monotonic();raw=ChatSurfaceHost.flowTuiStatus(host);status_times.append(time.monotonic()-tick)
                self.assertEqual(json.loads(raw)['run']['id'],run)
                self.pump();time.sleep(.005)
            after=[process.cpu_times() for process in cpu_tree()];cpu_seconds=sum(value.user+value.system for value in after)-base_cpu
            self.assertGreaterEqual(cpu_seconds,LIMITS['minimum_cpu_seconds']);self.assertGreaterEqual(len(pulses),LIMITS['minimum_pulses'])
            self.assertLess(max(status_times),LIMITS['status_seconds'])
            self.assertLess(max(b-a for a,b in zip(pulses,pulses[1:])),LIMITS['qt_gap_seconds'])
            request_nodes=[node for node in transcript_nodes() if node.property('authorLabel')=='YOU']
            self.assertEqual(len(request_nodes),1);request_node=request_nodes[0]
            jobs=self.store.snapshot(run)['jobs'];safe=next(row for row in jobs if row['key']=='safe');running=next(row for row in jobs if row['key']=='cpu')
            safe_result=safe['result'];wrapper=engine.newQObject(flow)
            result=timed('qml_safe_detail',lambda:wrapper.property('loadDetail').callWithInstance(wrapper,[engine.toScriptValue(safe['id'])]));self.assertFalse(result.isError(),result.toString())
            self.assertIn('Last safe accepted checkpoint',flow.property('jobDetail'))
            if missing_source:
                stopped_at=time.monotonic();(f.workspace/'source.txt').unlink()
            else:
                paused=cli('pause');self.assertEqual(paused['run']['state'],'PAUSED');self.assertEqual(paused['counts']['running'],1)
                self.assertTrue(cpu_process.is_running());stopped_at=time.monotonic()
                stopped=cli('cancel');self.assertEqual(stopped['run']['state'],'CANCELLED')
            self.wait(lambda:not runtime.status(run)['execution']['running'],LIMITS['terminal_seconds'])
            terminal_time=time.monotonic()-stopped_at;self.assertLess(terminal_time,LIMITS['terminal_seconds'])
            self.wait(lambda:all(not process.is_running() for process in self.owned),LIMITS['terminal_seconds'])
            final=runtime.status(run)
            self.assertEqual(final['run']['state'],'PAUSED' if missing_source else 'CANCELLED')
            if missing_source:self.assertEqual(final['run']['reason'],'HANDOFF_REQUIRED_SOURCE_MISSING')
            self.wait(lambda:flow.property('runState')==('PAUSED' if missing_source else 'CANCELLED'),LIMITS['terminal_seconds'])
            self.assertIn(request_node,transcript_nodes(),'Unchanged request node must survive status changes')
            self.assertEqual(final['counts']['running'],0);self.assertEqual(final['execution']['actual_inflight'],0)
            self.assertEqual(self.store.job(safe['id'])['result'],safe_result)
            detail=self.service.detail(running['id']);role=detail['role_io']['record']
            self.assertEqual(role['candidate_outputs'][0]['text'],'Partial proposal before CPU stop');self.assertEqual(role['missing_output_files'],['unfinished.md'])
            self.assertEqual(detail['result'],{})
            result=timed('qml_partial_detail',lambda:wrapper.property('loadDetail').callWithInstance(wrapper,[engine.toScriptValue(running['id'])]));self.assertFalse(result.isError(),result.toString())
            self.assertIn('Partial proposal before CPU stop',flow.property('jobDetail'));self.assertIn('unfinished.md',flow.property('jobDetail'))
            self.assertIsNotNone(self.service.status().get('control_receipt'));self.budget.check_budget()
            runtime.close();timer.stop();bridge._timer.stop()
            self.assertTrue(runtime._thread is None or not runtime._thread.is_alive())
            measured=dict(case='required-source-loss' if missing_source else 'ordinary-pause-cancel',cpu_seconds=round(cpu_seconds,6),
                qt_pulses=len(pulses),qt_max_gap_seconds=round(max(b-a for a,b in zip(pulses,pulses[1:])),6),
                max_status_seconds=round(max(status_times),6),cli_seconds=[round(value,6) for value in cli_times],
                external_cli_launch_seconds=[round(value,6) for value in launch_times],
                max_measured_operation_seconds={key:round(value,6) for key,value in spans.items()},
                maximum_status_publication_bytes=max(notify_sizes) if notify_sizes else None,
                qml_final_state=flow.property('runState'),
                process_teardown_seconds=[round(end-start,6) for start,end,cpu in teardown_spans],
                process_teardown_thread_cpu_seconds=[round(cpu,6) for start,end,cpu in teardown_spans],
                teardown_notify_overlap_seconds=round(max((max(0,min(end,b)-max(start,a)) for start,end,cpu in teardown_spans for a,b in notify_spans),default=0),6),
                longest_sql_step=([max(zip(sql_steps,sql_steps[1:]),key=lambda pair:pair[1][1]-pair[0][1])[0][0],round(max(b[1]-a[1] for a,b in zip(sql_steps,sql_steps[1:])),6)] if len(sql_steps)>1 else None),
                terminal_seconds=round(terminal_time,6),observed_owned_processes=len(self.owned),owned_processes_terminal=True,
                preserved_safe_result=True,saved_partial_files=1,missing_expected_files=1,limits=LIMITS)
            print('FLOW_LOAD_METRIC '+json.dumps(measured,sort_keys=True))
            self.assertLess(measured['qt_max_gap_seconds'],LIMITS['qt_gap_seconds'])
        finally:
            timer.stop()
            if self.store.run(run)['state'] not in ('CANCELLED','COMPLETED','FAILED'):runtime.cancel(run)
            runtime.close()
            for process in self.owned:
                if process.is_running():process.kill();process.wait(timeout=2)
            item.deleteLater();component.deleteLater();engine.deleteLater()
            QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete);self.app.processEvents()
            bridge.close();server.close();host.deleteLater()
            QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete);self.app.processEvents()
            self.budget.check_budget()

    def test_cpu_load_ordinary_pause_cancel_keeps_safe_and_partial_results(self):self.run_case(False)

    def test_required_source_loss_stops_the_owned_cpu_process_chain(self):self.run_case(True)


if __name__=='__main__':unittest.main()
