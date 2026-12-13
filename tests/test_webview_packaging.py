"""Local immutable packaging and bounded no-browser native ABI/producer checks.

The optional producer check uses an already verified loader supplied by the
approved build harness. This module never downloads or installs a dependency.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from backend.test_artifact_budget import ArtifactBudget
from tools import install_web_filter as setup

ROOT=Path(__file__).resolve().parents[1]


class WebViewPackagingTests(unittest.TestCase):
    def setUp(self):
        self.budget=ArtifactBudget(Path(tempfile.gettempdir()).resolve(),byte_cap=128*1024**2)
        self.budget.__enter__();self.owned=self.budget.path
        self.addCleanup(self.cleanup)
        self.directory=self.owned/'distribution';self.source=self.owned/'native/webview/gg_webview.cpp'
        self.source.parent.mkdir(parents=True);self.source.write_bytes(b'Owned packaging source fixture')
        self.pin=hashlib.sha256(self.source.read_bytes()).hexdigest()
        self.root_patch=patch.object(setup,'ROOT',self.owned);self.root_patch.start();self.addCleanup(self.root_patch.stop)

    def cleanup(self):
        try:self.budget.check_budget()
        finally:self.budget.__exit__(None,None,None)
        self.assertFalse(self.owned.exists())

    def publish(self,content):
        built=self.owned/'compiled.dll';built.write_bytes(content)
        return setup.publish_host(built,self.directory,source_sha256=self.pin)

    def test_digest_publication_keeps_previous_binary_and_reuses_identical_target(self):
        first=self.publish(b'Owned previous DLL fixture');previous=self.directory/first['library_file']
        before=previous.read_bytes();second=self.publish(b'Owned next DLL fixture')
        self.assertNotEqual(first['library_file'],second['library_file'])
        self.assertEqual(previous.read_bytes(),before)
        self.assertEqual(json.loads((self.directory/'webview-build.json').read_text()),second)
        current=self.directory/second['library_file'];identity=current.stat().st_ino
        self.assertEqual(self.publish(b'Owned next DLL fixture'),second)
        self.assertEqual(current.stat().st_ino,identity,'A digest file is never replaced')
        self.assertEqual(list(self.directory.glob('*.tmp')),[])

    def test_manifest_replace_failure_keeps_previous_selection(self):
        first=self.publish(b'Owned previous DLL fixture');manifest=self.directory/'webview-build.json';before=manifest.read_bytes()
        with patch.object(setup.os,'replace',side_effect=OSError('Owned injected manifest failure')):
            with self.assertRaises(OSError):self.publish(b'Owned next DLL fixture')
        self.assertEqual(manifest.read_bytes(),before)
        self.assertEqual((self.directory/first['library_file']).read_bytes(),b'Owned previous DLL fixture')
        self.assertEqual(list(self.directory.glob('*.tmp')),[])

    def test_changed_source_and_immutable_collision_fail_before_manifest_replacement(self):
        first=self.publish(b'Owned previous DLL fixture');manifest=self.directory/'webview-build.json';before=manifest.read_bytes()
        self.source.write_bytes(b'Changed build source')
        with self.assertRaisesRegex(ValueError,'WEBVIEW_BUILD_SOURCE_CHANGED'):self.publish(b'Owned next DLL fixture')
        self.source.write_bytes(b'Owned packaging source fixture')
        content=b'Owned next DLL fixture';digest=hashlib.sha256(content).hexdigest()
        (self.directory/('gg_webview-'+digest[:12]+'.dll')).write_bytes(b'Changed immutable target')
        with self.assertRaisesRegex(ValueError,'WEBVIEW_IMMUTABLE_LIBRARY_CHANGED'):self.publish(content)
        self.assertEqual(manifest.read_bytes(),before)
        self.assertTrue((self.directory/first['library_file']).is_file())


@unittest.skipUnless(os.name=='nt','Windows native distribution ABI')
class WebViewDistributionTests(unittest.TestCase):
    def setUp(self):
        self.budget=ArtifactBudget(Path(tempfile.gettempdir()).resolve(),byte_cap=128*1024**2)
        self.budget.__enter__();self.owned=self.budget.path;self.addCleanup(self.cleanup)

    def cleanup(self):
        try:self.budget.check_budget()
        finally:self.budget.__exit__(None,None,None)
        self.assertFalse(self.owned.exists())

    def child(self,code,*arguments,env=None):
        environment=os.environ.copy() if env is None else env.copy()
        environment.pop('GG_WEBVIEW_LIBRARY',None);environment['QT_QPA_PLATFORM']='offscreen'
        ran=subprocess.run([sys.executable,'-X','utf8','-B','-c',code,*map(str,arguments)],cwd=ROOT,
                           env=environment,capture_output=True,text=True,timeout=25,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        self.assertEqual(ran.returncode,0,(ran.stdout+ran.stderr)[-3500:])
        return json.loads(ran.stdout)

    def test_actual_distribution_standard_loader_and_no_handle_ABI(self):
        result=self.child(r'''
import ctypes,hashlib,json
from pathlib import Path
from backend import windows_webview as driver
directory=Path.cwd()/'backend/native/windows-x86_64'
metadata=json.loads((directory/'webview-build.json').read_text())
assert driver.LIBRARY_PATH==directory/metadata['library_file']
assert hashlib.sha256(driver.LIBRARY_PATH.read_bytes()).hexdigest()==metadata['dll_sha256']
lib=driver.library();assert driver.library() is lib
assert lib.ggwv_create(0,None,None)==0
assert lib.ggwv_create_popup(0,0)==0
lib.ggwv_destroy(0);lib.ggwv_bounds(0,0,0,0,0);lib.ggwv_show(0,0)
assert lib.ggwv_download_directory(0,None)==0
assert lib.ggwv_navigate(0,None)==0 and lib.ggwv_command(0,0)==0
assert lib.ggwv_eval(0,0,None)==0 and lib.ggwv_devtools(0,0,None,None,None)==0
assert lib.ggwv_poll(0,None,0)==0
print(json.dumps({'status':'PASS','library_file':metadata['library_file'],'dll_sha256':metadata['dll_sha256'],'ABI_exports':11,'native_view_created':False}))
''')
        self.assertEqual(result['status'],'PASS');self.assertFalse(result['native_view_created'])

    def test_exact_native_producer_poll_driver_save_and_owned_database(self):
        loader=os.environ.get('GG_WEBVIEW_CODE_LOADER','')
        if not loader:self.skipTest('Approved build supplies its verified temporary x64 loader; no test download')
        loader=Path(loader).resolve();self.assertTrue(loader.is_file())
        from backend.platform_build import build_environment,build_tool
        environment=build_environment();environment.update(TEMP=str(self.owned),TMP=str(self.owned))
        source=ROOT/'native/webview/gg_webview.cpp';probe=self.owned/'producer_probe.cpp'
        # Include the entire real implementation. Only a separate, undistributed
        # probe gains a seed entry point; all emitted fields and poll bytes use
        # production navigationStart/navigationComplete/View::emit/ggwv_poll.
        probe.write_text('#include "'+source.as_posix()+'"\n'+r'''
API Handle __cdecl gg_code_seed(int scenario) {
 auto v=std::make_shared<View>(); const Handle handle=nextHandle++; views[handle]=v;
 const std::wstring oldUrl=L"https://github.com/old/project";
 std::wstring finalUrl=L"https://github.com/new/project";
 if(scenario==2)finalUrl=L"https://github.com/login/oauth/authorize";
 navigationStart(v,1,oldUrl,false);
 if(scenario==3){
  navigationStart(v,2,finalUrl,false);
  navigationComplete(v,1,oldUrl,true,0,200);
 }else navigationStart(v,1,finalUrl,true);
 v->emit("{\"type\":\"url\",\"url\":"+quote(finalUrl)+"}");
 navigationComplete(v,scenario==3?2:1,finalUrl,true,0,scenario==1?404:200);
 return handle;
}
''',encoding='utf-8')
        dll=self.owned/'producer_probe.dll'
        command=[build_tool('cl.exe',environment),'/nologo','/EHsc','/std:c++17','/O2','/MD','/LD',
                 '/I'+str(ROOT/'.runtime/web-filter-probe/sdk/build/native/include'),str(probe),
                 '/Fe:'+str(dll),'/Fo:'+str(self.owned/'producer_probe.obj'),'/link',str(loader),
                 'user32.lib','ole32.lib','oleaut32.lib','version.lib','advapi32.lib','shlwapi.lib']
        built=subprocess.run(command,cwd=self.owned,env=environment,capture_output=True,timeout=60,creationflags=subprocess.CREATE_NO_WINDOW)
        self.assertEqual(built.returncode,0,(built.stdout+built.stderr).decode('utf-8','replace')[-2500:])
        self.budget.check_budget()
        result=self.child(r'''
import ctypes,hashlib,json,sys,time
from pathlib import Path
from PySide6.QtCore import QCoreApplication,QEvent
from PySide6.QtWidgets import QApplication
from backend import windows_webview as driver,research_desk as desk,research_workbench as wb,research_workbench_service as service
app=QApplication([]);app.setQuitOnLastWindowClosed(False)
desk.ROOT=Path(sys.argv[2])/'owned-desk'
# This probe is deliberately distinct from the distributed library. Its digest
# is the one recorded in fixture provenance, never the distribution digest.
driver.LIBRARY_PATH=Path(sys.argv[1]);lib=driver.library()
lib.gg_code_seed.argtypes=[ctypes.c_int];lib.gg_code_seed.restype=ctypes.c_uint64
probe_hash=hashlib.sha256(driver.LIBRARY_PATH.read_bytes()).hexdigest()
views=[];saved=[]
try:
 for scenario in range(4):
  view=driver.WindowsFilteredWebView();views.append(view);view._timer.stop();view._refresh_timer.stop()
  assert view.window() is None
  view._ensure_view=lambda:None;view._sync_geometry=lambda:None
  handle=lib.gg_code_seed(scenario);assert handle;view._token[0]=handle
  required=lib.ggwv_poll(handle,None,0);assert required>8 and lib.ggwv_poll(handle,None,0)==required
  view._buffer=ctypes.create_string_buffer(8);view._pump()
  assert lib.ggwv_poll(handle,None,0)==0
  if scenario in (1,2):
   assert not view.repositoryNavigationAvailable
   assert json.loads(view.saveRepositorySource())['status']=='ERROR'
   continue
  assert view.repositoryNavigationAvailable
  packet=view._repository_navigation;assert packet['producer']['native_library']==probe_hash
  queued=json.loads(view.saveRepositorySource());assert queued['status']=='QUEUED'
  deadline=time.monotonic()+8
  while time.monotonic()<deadline:
   reply=service.result(queued['ticket'])
   if reply['status']!='RUNNING':break
   time.sleep(.005)
  assert reply['status']=='COMPLETE',reply
  result=reply['result'];assert result['status']=='REPOSITORY_IDENTITY_RECORDED',result
  identity=result['identity'];assert identity['current_dependency_state']=='UNKNOWN'
  assert not identity['permanent_rename_verified'];saved.append(identity)
  assert identity['state']==('BROWSER_REDIRECT_OBSERVED' if scenario==0 else 'BROWSER_DESTINATION_OBSERVED')
  assert identity['chain']==(['https://github.com/old/project','https://github.com/new/project'] if scenario==0 else ['https://github.com/new/project'])
 first=wb.capture_source('https://github.com/old/project');second=wb.capture_source('https://github.com/new/project')
 assert first['source_id']==second['source_id']
 assert wb.source_card('SOURCE',first['source_id'])['source_links_total']==2
 with wb._db() as db:assert db.execute('SELECT COUNT(*) FROM wb_browser_repository_navigation').fetchone()[0]==2
 print(json.dumps({'status':'PASS','source_producer_poll_driver_cases':4,'saved_browser_records':2,'http_auth_negative_cases':2,'old_completion_preserves_direct_capture':True,'same_LINK_source':True,'probe_native_digest_bound':True,'browser_or_window_created':False}))
finally:
 for view in views:view.close();view.deleteLater()
 QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
 service._POOL.shutdown(wait=True)
''',dll,self.owned,env=environment)
        self.assertEqual(result['status'],'PASS');self.assertEqual(result['source_producer_poll_driver_cases'],4)
        self.assertFalse(result['browser_or_window_created'])


if __name__=='__main__':unittest.main()
