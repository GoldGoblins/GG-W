"""Bounded CODE producer/consumer journeys; no external browser navigation."""
from __future__ import annotations

import json
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import subprocess
import sys
import tempfile
import time
from pathlib import Path
import unittest
from unittest.mock import patch

from PySide6.QtCore import QObject,Slot,QCoreApplication,QEvent
from PySide6.QtQml import QJSEngine,QQmlEngine
from PySide6.QtWidgets import QApplication
from backend import research_desk as desk,research_workbench as wb,research_workbench_service as service
from backend import windows_webview as browser
from backend.test_artifact_budget import ArtifactBudget
from shiboken6 import isValid

ROOT=Path(__file__).resolve().parents[1]
OLD='https://github.com/old/project'
NEW='https://github.com/new/project'


class RepositoryNavigationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        self.budget=ArtifactBudget(Path(tempfile.gettempdir()).resolve());self.budget.__enter__()
        self.owned=self.budget.path;self.before=desk.ROOT;desk.ROOT=self.owned/'desk';self.views=[];self.tickets=[]
        self.addCleanup(self.cleanup)

    def cleanup(self):
        try:
            for ticket in self.tickets:self.result(ticket)
            for view in self.views:
                if isValid(view):view.close();view.deleteLater()
            QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
            self.budget.check_budget()
        finally:
            desk.ROOT=self.before;self.budget.__exit__(None,None,None)
        self.assertFalse(self.owned.exists())

    def view(self):
        view=browser.WindowsFilteredWebView();view._timer.stop();view._refresh_timer.stop();self.views.append(view)
        self.assertIsNone(view.window(),'The producer fixture must never acquire a native window')
        return view

    def start(self,view,identifier,url,redirect=False):
        view._event(dict(type='load',status=0,navigation_id=str(identifier),url=url,is_redirected=redirect))

    def complete(self,view,identifier,chain,*,status=2,http=200,error=0,final=None):
        final=final or chain[-1]
        view._event(dict(type='url',url=final))
        view._event(dict(type='load',status=status,navigation_id=str(identifier),url=final,
                        redirect_chain=chain,http_status=http,error=error))

    def ready(self,chain=None,identifier=1):
        chain=chain or [OLD,NEW];view=self.view()
        for i,url in enumerate(chain):self.start(view,identifier,url,i>0)
        self.complete(view,identifier,chain)
        self.assertTrue(view.repositoryNavigationAvailable)
        return view

    def result(self,ticket):
        deadline=time.monotonic()+8
        while time.monotonic()<deadline:
            value=service.result(ticket)
            if value['status']!='RUNNING':return value
            time.sleep(.005)
        self.fail('Owned repository save did not finish')

    def save(self,view):
        queued=json.loads(view.saveRepositorySource());self.assertEqual(queued['status'],'QUEUED',queued)
        self.tickets.append(queued['ticket']);reply=self.result(queued['ticket'])
        self.assertEqual(reply['status'],'COMPLETE',reply)
        self.assertEqual(reply['result']['status'],'REPOSITORY_IDENTITY_RECORDED',reply)
        return reply['result']

    def test_native_bound_explicit_save_common_source_and_exact_public_original(self):
        before=wb.capture_source(OLD,note='First incoming catalog')
        result=self.save(self.ready())
        identity=result['identity']
        self.assertEqual(identity['state'],'BROWSER_REDIRECT_OBSERVED')
        self.assertEqual(identity['canonical_repository'],NEW)
        self.assertFalse(identity['permanent_rename_verified'])
        self.assertEqual(identity['current_dependency_state'],'UNKNOWN')
        after=wb.capture_source(NEW,note='Second incoming catalog')
        self.assertEqual(before['source_id'],after['source_id'])
        card=wb.source_card('SOURCE',before['source_id'])
        self.assertEqual(card['group_key'],NEW)
        self.assertEqual(card['source_links_total'],2)
        self.assertEqual({row['original_url'] for row in card['source_links']},{OLD,NEW})
        evidence=identity['evidence'];material=wb.observation(evidence['session'],evidence['observation_id'],offset=0,expected_version=evidence['version'])
        original=json.loads(material['text'])
        self.assertEqual(original['chain'],[OLD,NEW])
        self.assertNotIn('runtime_id',original);self.assertNotIn('navigation_id',original);self.assertNotIn('producer',original)

    def test_repeated_save_reuses_observation_and_never_grants_new_effects(self):
        view=self.ready();first=self.save(view);second=self.save(view)
        self.assertFalse(first['reused']);self.assertTrue(second['reused'])
        self.assertEqual(first['identity']['evidence'],second['identity']['evidence'])
        self.assertEqual(first['authority'],'NONE')
        with wb._db() as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM wb_browser_repository_navigation').fetchone()[0],1)

    def test_historical_alias_survives_later_direct_destination_capture(self):
        self.save(self.ready())
        first=wb.capture_source(OLD,note='Incoming old source',occurrence='before-old')
        second=wb.capture_source(NEW,note='Incoming new source',occurrence='before-new')
        self.assertEqual(first['source_id'],second['source_id'])
        self.assertEqual(wb.source_card('SOURCE',first['source_id'])['source_links_total'],2)
        direct=self.save(self.ready([NEW]))
        self.assertEqual(direct['identity']['state'],'BROWSER_DESTINATION_OBSERVED')
        third=wb.capture_source(NEW,note='Later direct source',occurrence='after-new')
        self.assertEqual(first['source_id'],third['source_id'])
        for identifier in {first['source_id'],second['source_id'],third['source_id']}:
            card=wb.source_card('SOURCE',identifier)
            self.assertEqual(card['source_links_total'],3)
            self.assertEqual({row['original_url'] for row in card['source_links']},{OLD,NEW})
            self.assertEqual(card['group_key'],NEW)
            self.assertEqual(card['browser_identity']['current_dependency_state'],'UNKNOWN')
        with desk._db() as db:self.assertEqual(db.execute("SELECT COUNT(*) FROM sources WHERE kind='LINK'").fetchone()[0],1)

    def test_redirect_changed_file_or_commit_never_aliases_document_sources(self):
        commit1='a'*40;commit2='b'*40
        changes=[(commit1,'src/A.py',commit2,'src/B.py'),
                 (commit1,'src/only-file-before.py',commit1,'src/only-file-after.py'),
                 (commit1,'src/only-commit.py',commit2,'src/only-commit.py')]
        for index,(oldcommit,oldpath,newcommit,newpath) in enumerate(changes):
            with self.subTest(oldpath=oldpath,newpath=newpath,newcommit=newcommit):
                oldfile=OLD+'/blob/'+oldcommit+'/'+oldpath;newfile=NEW+'/blob/'+newcommit+'/'+newpath
                identity=self.save(self.ready([oldfile,newfile],index+1))['identity']
                self.assertEqual(identity['state'],'BROWSER_REDIRECT_OBSERVED')
                first=wb.capture_source(oldfile);second=wb.capture_source(newfile)
                self.assertNotEqual(first['source_id'],second['source_id'])
                for captured,url,commit,path in [(first,oldfile,oldcommit,oldpath),(second,newfile,newcommit,newpath)]:
                    card=wb.source_card('SOURCE',captured['source_id'])
                    self.assertEqual(card['group_key'],NEW)
                    self.assertEqual(card['source_links_total'],1)
                    self.assertEqual(card['source_links'][0]['original_url'],url)
                    self.assertEqual(card['identity']['file_path'],path)
                    self.assertEqual(card['identity']['url_revision'],commit)
                one=wb.observe('file-before-'+str(index),oldfile,'Read of '+oldpath+' at '+oldcommit)
                two=wb.observe('file-after-'+str(index),newfile,'Read of '+newpath+' at '+newcommit)
                self.assertNotEqual(one['observation_id'],two['observation_id'])
                self.assertNotEqual(one['version'],two['version'])

    def test_native_view_lifetime_change_revokes_old_capture_and_reused_native_id_is_distinct(self):
        view=self.ready();first=self.save(view);old_runtime=view._navigation_runtime
        view._window_changed(None)
        self.assertNotEqual(view._navigation_runtime,old_runtime)
        self.assertFalse(view.repositoryNavigationAvailable)
        self.assertEqual(json.loads(view.saveRepositorySource())['status'],'ERROR')
        self.start(view,1,OLD);self.start(view,1,NEW,True);self.complete(view,1,[OLD,NEW])
        second=self.save(view)
        self.assertNotEqual(first['identity']['evidence']['observation_id'],second['identity']['evidence']['observation_id'])
        with wb._db() as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM wb_browser_repository_navigation').fetchone()[0],2)

    def test_late_old_navigation_cannot_replace_current_and_no_redirect_is_not_alias(self):
        view=self.view();self.start(view,1,OLD);self.start(view,2,NEW)
        self.complete(view,1,[OLD])
        self.assertFalse(view.repositoryNavigationAvailable)
        self.complete(view,2,[NEW])
        identity=self.save(view)['identity']
        self.assertEqual(identity['state'],'BROWSER_DESTINATION_OBSERVED')
        self.assertEqual(identity['original_repository'],NEW)
        self.assertEqual(wb.repository_identity(OLD)['identity']['state'],'NOT_OBSERVED')

    def test_http_and_repository_case_normalization_preserve_actual_distinct_transport_steps(self):
        chain=['http://github.com/Old/Project','https://github.com/old/project',NEW]
        identity=self.save(self.ready(chain))['identity']
        self.assertEqual(identity['original_url'],chain[0])
        self.assertEqual(identity['canonical_repository'],NEW)
        self.assertEqual(identity['chain'],[OLD,OLD,NEW])
        self.assertFalse(identity['permanent_rename_verified'])

    def test_http_failure_unknown_status_and_incomplete_chain_never_become_identity(self):
        for status,http,error in [(3,404,7),(2,0,0),(2,None,0),(2,True,0),(2,404,0),(2,200,7)]:
            with self.subTest(status=status,http=http,error=error):
                view=self.view();self.start(view,1,OLD);self.start(view,1,NEW,True)
                self.complete(view,1,[OLD,NEW],status=status,http=http,error=error)
                self.assertFalse(view.repositoryNavigationAvailable)
                self.assertEqual(json.loads(view.saveRepositorySource())['status'],'ERROR')
        view=self.view();self.start(view,1,OLD);self.complete(view,1,[OLD,NEW])
        self.assertFalse(view.repositoryNavigationAvailable)
        self.assertEqual(wb.repository_identity(OLD)['identity']['state'],'NOT_OBSERVED')

    def test_auth_and_non_repository_destinations_fail_closed(self):
        for target in ['https://github.com/login/oauth/authorize','https://github.com/settings/profile',
            'https://github.com/orgs/openai','https://github.com/search/repositories',
            'https://accounts.github.com/oauth/authorize','https://example.org/new/project',
            NEW+'?code=not-a-credential-fixture',NEW+'?state=not-a-credential-fixture']:
            with self.subTest(target=target):
                view=self.view();self.start(view,1,OLD);self.start(view,1,target,True);self.complete(view,1,[OLD,target])
                self.assertFalse(view.repositoryNavigationAvailable)
                self.assertEqual(json.loads(view.saveRepositorySource())['status'],'ERROR')

    def test_changed_document_loop_overflow_and_missing_generation_cannot_save(self):
        view=self.ready();view._event(dict(type='url',url='https://github.com/unrelated/repository'))
        self.assertFalse(view.repositoryNavigationAvailable)
        view=self.view();self.start(view,1,OLD)
        for i in range(17):self.start(view,1,OLD+'/tree/branch'+str(i),True)
        self.complete(view,1,[OLD]+[OLD+'/tree/branch'+str(i) for i in range(17)])
        self.assertFalse(view.repositoryNavigationAvailable)
        view=self.view();self.start(view,1,OLD);self.start(view,1,OLD,True);self.complete(view,1,[OLD,OLD])
        self.assertFalse(view.repositoryNavigationAvailable)
        view=self.view();view._event(dict(type='load',status=0,url=OLD));self.complete(view,1,[OLD])
        self.assertFalse(view.repositoryNavigationAvailable)

    def test_public_json_and_generic_observation_cannot_mint_browser_identity(self):
        view=self.ready();packet=view._repository_navigation
        self.assertEqual(service.submit('__native_repository_navigation',packet)['reason'],'UI_OPERATION_NOT_AVAILABLE')
        with self.assertRaisesRegex(ValueError,'UNKNOWN_WORKBENCH_OPERATION'):
            wb.command('__native_repository_navigation',packet)
        wb.observe('ordinary-public-caller',OLD,json.dumps(packet),title='Caller-declared JSON',content_format='JSON')
        self.assertEqual(wb.repository_identity(OLD)['identity']['state'],'NOT_OBSERVED')
        self.assertNotIn('__native_repository_navigation',wb._OPERATIONS)

    def test_files_commits_and_read_revisions_remain_separate_and_damage_is_visible(self):
        commit1='a'*40;commit2='b'*40
        oldfile=OLD+'/blob/'+commit1+'/src/A.py';newfile=NEW+'/blob/'+commit1+'/src/A.py'
        identity=self.save(self.ready([oldfile,newfile]))['identity']
        self.assertEqual(identity['original_document']['file_path'],'src/A.py')
        first=wb.capture_source(oldfile);same=wb.capture_source(newfile);other=wb.capture_source(NEW+'/blob/'+commit2+'/src/A.py')
        self.assertEqual(first['source_id'],same['source_id']);self.assertNotEqual(first['source_id'],other['source_id'])
        one=wb.observe('file-read-one',oldfile,'First retained read');two=wb.observe('file-read-two',newfile,'Different retained read')
        self.assertNotEqual(one['observation_id'],two['observation_id']);self.assertNotEqual(one['version'],two['version'])
        with wb._db() as db:db.execute('UPDATE wb_observations SET body=? WHERE id=?',('Damaged proof',identity['evidence']['observation_id']))
        self.assertEqual(wb.repository_identity(OLD)['identity']['state'],'STALE_OR_MISSING')
        self.assertEqual(wb.source_card('SOURCE',first['source_id'])['browser_identity']['state'],'STALE_OR_MISSING')

    def test_exact_normal_web_save_and_poll_handlers_use_private_producer_and_current_receipt(self):
        view=self.ready()
        class Bridge(QObject):
            @Slot(str,result=str)
            def researchCommand(self,raw):
                request=json.loads(raw)
                if request['op']!='workbench_result':raise AssertionError('Only existing result polling is needed')
                return json.dumps(service.result(request['payload']['ticket']))
        bridge=Bridge();engine=QJSEngine()
        QQmlEngine.setObjectOwnership(view,QQmlEngine.CppOwnership)
        QQmlEngine.setObjectOwnership(bridge,QQmlEngine.CppOwnership)
        engine.globalObject().setProperty('producer',engine.newQObject(view));engine.globalObject().setProperty('bridge',engine.newQObject(bridge))
        source=(ROOT/'qml/components/WebPane.qml').read_text(encoding='utf-8')
        function=source[source.index('    function saveRepositorySource()'):source.index('    Timer {',source.index('    function saveRepositorySource()'))]
        poll_start=source.index('        onTriggered:{',source.index(function))+len('        onTriggered:{')
        poll=source[poll_start:source.index('\n        }\n    }',poll_start)]
        engine.evaluate('var root={repositoryCaptureAvailable:true,repositoryTicket:"",repositoryNotice:"",liveEngine:function(){return producer;},_parse:JSON.parse,Window:{window:{surfaceHost:bridge}}};')
        answer=engine.evaluate('(function(){'+function+';return saveRepositorySource();})()')
        self.assertFalse(answer.isError(),answer.toString());self.assertTrue(answer.toBool())
        ticket=engine.evaluate('root.repositoryTicket').toString();self.tickets.append(ticket);self.result(ticket)
        complete=engine.evaluate('(function(){'+poll+'})()');self.assertFalse(complete.isError(),complete.toString())
        notice=engine.evaluate('root.repositoryNotice').toString();self.assertIn(OLD,notice);self.assertIn(NEW,notice)
        self.assertEqual(engine.evaluate('root.repositoryTicket').toString(),'')
        self.assertEqual(wb.repository_identity(OLD)['identity']['state'],'BROWSER_REDIRECT_OBSERVED')

    @unittest.skipUnless(os.name=='nt','Windows native producer compile')
    def test_actual_native_source_compiles_and_exact_producer_helpers_execute_without_browser(self):
        from backend.platform_build import build_environment,build_tool
        sdk=ROOT/'.runtime/web-filter-probe/sdk/build/native/include'
        self.assertTrue((sdk/'WebView2.h').is_file(),'Reuse the already installed SDK headers; do not download in a test')
        environment=build_environment();compiler=build_tool('cl.exe',environment)
        environment.update(TEMP=str(self.owned),TMP=str(self.owned))
        native=ROOT/'native/webview/gg_webview.cpp'
        base=[compiler,'/nologo','/EHsc','/std:c++17','/O2','/MD','/I'+str(sdk)]
        full=subprocess.run([*base,'/c',str(native),'/Fo:'+str(self.owned/'host.obj')],cwd=self.owned,env=environment,capture_output=True,timeout=50,creationflags=subprocess.CREATE_NO_WINDOW)
        self.assertEqual(full.returncode,0,(full.stdout+full.stderr).decode('utf-8','replace')[-3000:])
        text=native.read_text(encoding='utf-8');prefix=text[:text.index('static std::map<Handle, std::shared_ptr<View>> views;')]
        harness=self.owned/'producer.cpp'
        harness.write_text(prefix+r'''
#include <iostream>
int main(){
 auto v=std::make_shared<View>();
 navigationStart(v,1,L"https://github.com/old/project",false);
 navigationStart(v,1,L"https://github.com/new/project",true);
 navigationComplete(v,1,L"https://github.com/new/project",true,0,200);
 auto later=std::make_shared<View>();
 navigationStart(later,2,L"https://github.com/old/project",false);
 navigationStart(later,3,L"https://github.com/new/project",false);
 navigationComplete(later,2,L"https://github.com/old/project",true,0,200);
 navigationComplete(later,3,L"https://github.com/new/project",true,0,200);
 for(const auto &event:v->events)std::cout<<event<<"\n";
 for(const auto &event:later->events)std::cout<<event<<"\n";
}
''',encoding='utf-8')
        exe=self.owned/'producer.exe'
        built=subprocess.run([*base,str(harness),'/Fe:'+str(exe),'/Fo:'+str(self.owned/'producer.obj'),'/link','user32.lib','ole32.lib','oleaut32.lib'],cwd=self.owned,env=environment,capture_output=True,timeout=50,creationflags=subprocess.CREATE_NO_WINDOW)
        self.assertEqual(built.returncode,0,(built.stdout+built.stderr).decode('utf-8','replace')[-3000:])
        ran=subprocess.run([str(exe)],cwd=self.owned,env=environment,capture_output=True,text=True,timeout=5,creationflags=subprocess.CREATE_NO_WINDOW)
        self.assertEqual(ran.returncode,0,ran.stderr[-500:]);rows=[json.loads(line) for line in ran.stdout.splitlines()]
        self.assertEqual(rows[1]['is_redirected'],True)
        self.assertEqual(rows[2]['redirect_chain'],[OLD,NEW]);self.assertEqual(rows[2]['http_status'],200)
        self.assertEqual(rows[5]['redirect_chain'],[])  # Completion2 cannot borrow current navigation3.
        self.assertEqual(rows[6]['redirect_chain'],[NEW])
        self.budget.check_budget()

    def test_actual_qml_sources_compile_without_creating_browser_or_window(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtQml import QQmlComponent,QQmlEngine,qmlRegisterType
        if not browser._registered:
            qmlRegisterType(browser.WindowsFilteredWebView,'GG.NativeWeb',1,0,'GGNativeWebView');browser._registered=True
        engine=QQmlEngine()
        try:
            for name in ['WindowsFilteredWebView.qml','WebPane.qml']:
                component=QQmlComponent(engine);component.loadUrl(QUrl.fromLocalFile(str(ROOT/'qml/components'/name)))
                deadline=time.monotonic()+8
                while component.status()==QQmlComponent.Loading and time.monotonic()<deadline:self.app.processEvents();time.sleep(.005)
                self.assertEqual(component.status(),QQmlComponent.Ready,[e.toString() for e in component.errors()])
                component.deleteLater()
            self.assertEqual(self.views,[])
        finally:
            engine.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)


if __name__=='__main__':unittest.main()
