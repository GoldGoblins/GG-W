"""Bounded local metadata/player paths. No external clips, accounts or network."""
from __future__ import annotations

from contextlib import ExitStack
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch
import wave

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
os.environ.setdefault('QT_QUICK_BACKEND','software')
os.environ.setdefault('QML_DISABLE_DISK_CACHE','1')
from PySide6.QtCore import QCoreApplication,QEvent,QObject,QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlComponent,QQmlEngine
from PySide6.QtQuick import QQuickWindow
from backend import media_audio_metadata as tags,media_contract as contract,media_host as host,media_qt_audio as audio
from backend.media_index import MediaIndex,view_request
from backend.test_artifact_budget import ArtifactBudget
from tests.test_media_catalog_service import IsolatedBridge
from tests.test_media_video import FAKE_PLAYER,Bridge


def chunk(name,data):return name+struct.pack('<I',len(data))+data+(b'\0' if len(data)%2 else b'')


class MediaMetadataRevisionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QGuiApplication.instance() or QGuiApplication([])

    def setUp(self):
        self.budget=ArtifactBudget(Path(tempfile.gettempdir()).resolve());self.budget.__enter__()
        self.addCleanup(self.budget.__exit__,None,None,None)
        self.root=self.budget.path;self.library=self.root/'library';self.library.mkdir()
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(contract,'STATE_DIR',self.root/'state'))
        self.stack.enter_context(patch.object(contract,'library_roots',return_value=[self.library]))
        for key,value in dict(_item=None,_backend='',_paused=False,_library_items={},_library_page_items=[],_library_page_state={},
                _extra_items=[],_qml_position=0.,_qml_duration=0.,_qml_generation=0,_library_error='',_library_revision=0,
                _library_busy=False,_library_collection='',_library_children={},_want_source='').items():
            self.stack.enter_context(patch.object(host,key,value))
        self.stack.enter_context(patch.object(host,'_catalog_rows',return_value=[]))
        self.stack.enter_context(patch.object(host,'_cliamp_alive',return_value=False))
        self.stack.enter_context(patch.object(host,'_stop_spectrum_stream'))
        self.stack.enter_context(patch.object(contract,'_http_get',side_effect=AssertionError('No network authorized')))
        self.stack.enter_context(patch('urllib.request.urlopen',side_effect=AssertionError('No network authorized')))
        contract.save_prefs(dict(mode='MUSIC'))
        self.addCleanup(self.clear_audio)
        self.windows=[];self.bridges=[]

    def clear_audio(self):
        audio.stop()
        if audio._player is not None:audio._player.setSource(QUrl())
        self.app.processEvents()

    def until(self,predicate,timeout=5):
        end=time.monotonic()+timeout
        while time.monotonic()<end:
            self.app.processEvents()
            if predicate():return
            time.sleep(.005)
        self.fail('Owned MEDIA case exceeded fixed5s bound')

    def wav(self,name='Tone.wav',*,title='Tone A',seed=101,license='CC0-local',source='urn:owned:tone:a',side=True):
        path=self.library/name
        with wave.open(str(path),'wb') as stream:
            stream.setnchannels(1);stream.setsampwidth(2);stream.setframerate(8000)
            stream.writeframes(b''.join(struct.pack('<h',int(2000*math.sin(2*math.pi*220*i/8000))) for i in range(24000)))
        info=b'INFO'+chunk(b'INAM',title.encode()+b'\0')+chunk(b'ICOP',license.encode()+b'\0')+chunk(b'ISRC',source.encode()+b'\0')
        declared=dict(seed=seed,prompt='Owned tone; no outside recording',workflow={'nodes':[{'command':'must remain inert data'}]})
        raw=path.read_bytes()+chunk(b'LIST',info)+chunk(b'GGMD',json.dumps(declared,separators=(',',':')).encode())
        path.write_bytes(raw[:4]+struct.pack('<I',len(raw)-8)+raw[8:])
        if side:path.with_name(path.name+'.json').write_text(json.dumps(dict(title='Side A',license='CC0-side',source_ref='urn:owned:side:a'),separators=(',',':')),encoding='utf-8')
        return path

    def service(self):
        bridge=IsolatedBridge();service=bridge._media_library_service()
        self.bridges.append(bridge)
        service.index.initialize();service._ready=True;service._initial_eligible=False
        service._view=view_request('music');service._search_types=('music',)
        def close():
            try:service.close()
            finally:
                for name in ('_verify_pool','_metadata_pool','_discovery_pool','_initial_pool','_background_pool','_edit_pool','_pool'):
                    getattr(service,name).shutdown(wait=True,cancel_futures=True)
        self.addCleanup(close)
        return bridge,service

    def scene(self,bridge,*,fake=False):
        engine=QQmlEngine();component=QQmlComponent(engine)
        path=Path(__file__).resolve().parents[1]/'qml/components/MediaSurface.qml'
        source=path.read_text(encoding='utf-8')
        if fake:source=source.replace('MediaPlayer {',FAKE_PLAYER,1)
        component.setData(source.encode(),QUrl.fromLocalFile(str(path)))
        self.assertFalse(component.isError(),component.errors());root=component.create();self.assertIsNotNone(root,component.errors())
        window=QQuickWindow();window.resize(1000,700);root.setParentItem(window.contentItem());root.setWidth(1000);root.setHeight(700)
        root.setProperty('surfaceHost',bridge);window.show();window.requestActivate();self.app.processEvents()
        def close():
            root.setProperty('statusJson','{}');root.setProperty('surfaceHost',None)
            window.close();root.deleteLater();engine.deleteLater();window.deleteLater()
            self.app.processEvents();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
        self.addCleanup(close)
        self.windows.append((engine,component,window,root))
        return window,root

    def test_catalogue_keeps_separate_embedded_sidecar_revision_and_inert_workflow(self):
        path=self.wav()
        with patch('subprocess.run',side_effect=AssertionError('Metadata executed process')),patch('os.system',side_effect=AssertionError('Workflow executed')):
            row=contract.music_catalog()[0]
        metadata=row['metadata'];self.assertEqual(row['title'],'Side A');self.assertEqual(row['license'],'CC0-side')
        self.assertEqual(row['source_ref'],'urn:owned:side:a');self.assertEqual(metadata['embedded']['title'],'Tone A')
        self.assertEqual(metadata['embedded']['license'],'CC0-local');self.assertEqual(metadata['sidecar']['declared']['title'],'Side A')
        self.assertEqual(metadata['file_revision']['sha256'],hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertEqual(metadata['sidecar']['sha256'],hashlib.sha256(path.with_name(path.name+'.json').read_bytes()).hexdigest())
        self.assertEqual(row['seed'],101);self.assertEqual(metadata['workflow_execution'],'NEVER');self.assertFalse(metadata['origin_verified'])
        self.assertEqual(row['workflow']['nodes'][0]['command'],'must remain inert data')
        index=MediaIndex(self.root/'index.sqlite');index.initialize();index.ingest([row])
        public=index.browse(view_request('music'))['items'][0]
        self.assertEqual((public['id'],public['title'],public['license'],public['source_ref']),(row['id'],'Side A','CC0-side','urn:owned:side:a'))
        self.assertNotIn('source',public);self.assertNotIn('workflow',public)

    def test_normal_explicit_diagnose_rereads_same_size_mtime_and_revokes_old_revision(self):
        path=self.wav(side=False);row=contract.music_catalog()[0];old_stat=path.stat();old_hash=row['file_revision_sha256']
        bridge,service=self.service();service.index.ingest([row])
        raw=path.read_bytes().replace(b'Tone A',b'Tone B').replace(b'"seed":101',b'"seed":202');path.write_bytes(raw)
        os.utime(path,ns=(old_stat.st_atime_ns,old_stat.st_mtime_ns))
        self.assertEqual((path.stat().st_size,path.stat().st_mtime_ns),(old_stat.st_size,old_stat.st_mtime_ns))
        self.assertEqual(contract.music_catalog()[0]['title'],'Tone A')
        bridge.mediaLibraryDiagnose(row['id'])
        self.until(lambda:bool(service._diagnostic) and not service._diagnostic.get('running'))
        current=service.index.get(row['id']);self.assertEqual(current['title'],'Tone B');self.assertEqual(current['seed'],202)
        self.assertNotEqual(current['file_revision_sha256'],old_hash)
        self.assertEqual(current['metadata']['previous_file_revision']['sha256'],old_hash)
        self.assertEqual(current['metadata']['metadata_read'],'EXPLICIT_REREAD');self.assertFalse(current['metadata']['origin_verified'])
        self.assertEqual(current['metadata']['revision_history'][-1]['embedded']['title'],'Tone A')
        self.assertEqual(service._diagnostic['status'],'verified')
        self.assertFalse(current.get('availability_decoded',False),'A resource check became decoder proof')

    def test_explicit_refresh_rereads_embedded_and_sidecar_with_both_stat_hints_unchanged(self):
        path=self.wav();initial=contract.music_catalog()[0];side=path.with_name(path.name+'.json')
        stats=[path.stat(),side.stat()];bridge,service=self.service();service.index.ingest([initial])
        path.write_bytes(path.read_bytes().replace(b'Tone A',b'Tone B').replace(b'"seed":101',b'"seed":202'))
        side.write_bytes(side.read_bytes().replace(b'Side A',b'Side B').replace(b'urn:owned:side:a',b'urn:owned:side:b'))
        for target,stat in zip((path,side),stats):
            os.utime(target,ns=(stat.st_atime_ns,stat.st_mtime_ns))
            self.assertEqual((target.stat().st_size,target.stat().st_mtime_ns),(stat.st_size,stat.st_mtime_ns))
        bridge.mediaLibraryRefresh();self.until(lambda:not service._pending and not host._library_busy)
        current=service.index.get(initial['id']);metadata=current['metadata']
        self.assertEqual((current['title'],current['seed'],current['source_ref']),('Side B',202,'urn:owned:side:b'))
        self.assertEqual(metadata['embedded']['title'],'Tone B');self.assertNotEqual(current['file_revision_sha256'],initial['file_revision_sha256'])
        self.assertNotEqual(current['sidecar_revision_sha256'],initial['sidecar_revision_sha256'])
        self.assertEqual(metadata['revision_history'][-1]['embedded']['title'],'Tone A')
        self.assertEqual(metadata['revision_history'][-1]['sidecar']['declared']['title'],'Side A')
        self.assertFalse(metadata['origin_verified']);self.assertEqual(host._backend,'')

    def test_normal_refresh_distinguishes_native_move_copy_and_missing_source(self):
        path=self.wav();initial=contract.music_catalog()[0];bridge,service=self.service();service.index.ingest([initial])
        moved=path.with_name('Moved.wav');path.rename(moved);path.with_name(path.name+'.json').rename(moved.with_name(moved.name+'.json'))
        rows=contract.music_catalog();self.assertEqual(rows[0]['id'],initial['id'])
        self.assertEqual(rows[0]['metadata']['object_status'],'MOVED_NATIVE_IDENTITY')
        copied=moved.with_name('Copy.wav');shutil.copyfile(moved,copied)
        rows=contract.music_catalog();self.assertEqual(len(rows),2);self.assertEqual(len({r['id'] for r in rows}),2)
        copy=next(r for r in rows if r['source']==str(copied));self.assertIn(initial['id'],copy['metadata']['duplicate_object_ids'])
        self.assertEqual(copy['metadata']['object_status'],'DUPLICATE_BYTES_DISTINCT_OBJECT')
        service.index.ingest(rows);moved.unlink()
        bridge.mediaLibraryRefresh();self.until(lambda:not service._pending and not host._library_busy)
        missing=service.index.get(initial['id']);self.assertEqual(missing['local_source_state'],'MISSING',dict(error=host._library_error,scanned=sorted(service._scanned)))
        self.assertEqual(missing['metadata']['file_revision']['state'],'MISSING');self.assertEqual(missing['license'],'CC0-side')
        self.assertEqual(missing['metadata']['file_revision']['last_known_sha256'],initial['file_revision_sha256'])

    def test_revision_limits_and_invalid_sidecar_stay_unknown_without_partial_hash(self):
        path=self.wav();row=contract.music_catalog()[0]
        with patch.object(tags,'MAX_REVISION_BYTES',16):limited=contract.reread_local_item(row)
        self.assertEqual(limited['metadata']['file_revision']['state'],'UNKNOWN');self.assertIsNone(limited['file_revision_sha256'])
        with patch.object(tags.time,'monotonic',side_effect=[0,3]):timed=tags.AudioMetadataCache(self.root/'timed.json').inspect(path,force=True)
        self.assertEqual(timed['file_revision']['state'],'UNKNOWN');self.assertIsNone(timed['file_revision']['sha256'])
        side=path.with_name(path.name+'.json');side.write_bytes(b'{not JSON}')
        reread=contract.reread_local_item(row);self.assertEqual(reread['metadata']['sidecar']['state'],'INVALID')
        self.assertEqual(reread['title'],'Tone A');self.assertEqual(reread['license'],'CC0-local')

    def test_same_path_different_native_occurrence_keeps_old_object_separate(self):
        path=self.wav();initial=contract.music_catalog()[0];bridge,service=self.service();service.index.ingest([initial])
        replacement=self.library/'Replacement.wav';shutil.copyfile(path,replacement)
        self.assertNotEqual(path.stat().st_ino,replacement.stat().st_ino)
        os.replace(replacement,path)
        bridge.mediaLibraryRefresh();self.until(lambda:not service._pending and not host._library_busy)
        current=contract.music_catalog()[0];self.assertNotEqual(current['id'],initial['id'])
        old=service.index.get(initial['id']);self.assertEqual(old['local_source_state'],'REPLACED')
        self.assertEqual(old['metadata']['replacement_object_id'],current['id']);self.assertEqual(old['license'],initial['license'])
        self.assertEqual(old['metadata']['file_revision']['last_known_sha256'],initial['file_revision_sha256'])
        self.assertEqual(current['metadata']['replaced_occurrence']['object_id'],initial['id'])
        self.assertEqual(host._backend,'')

    def test_missing_then_distinct_native_reappearance_preserves_old_object_and_declarations(self):
        path=self.wav(side=False);initial=contract.music_catalog()[0];old_inode=path.stat().st_ino
        original=path.read_bytes();foreign=self.root/'foreign.wav';foreign.write_bytes(original)
        self.assertNotEqual(foreign.stat().st_ino,old_inode)
        # A cache miss with an old path hint still cannot make this separate
        # native occurrence become the old object, even with identical bytes.
        uncached=tags.AudioMetadataCache(self.root/'uncached.json').inspect(foreign,force=True,object_id_hint=initial['id'])
        self.assertNotEqual(uncached['object_id'],initial['id'])
        bridge,service=self.service();service.index.ingest([initial]);path.unlink()
        bridge.mediaLibraryRefresh();self.until(lambda:not service._pending and not host._library_busy)
        missing=service.index.get(initial['id']);self.assertEqual(missing['local_source_state'],'MISSING')
        self.assertEqual(missing['title'],initial['title']);self.assertEqual(missing['license'],initial['license'])
        foreign.replace(path);bridge.mediaLibraryRefresh();self.until(lambda:not service._pending and not host._library_busy)
        current=contract.music_catalog()[0];old=service.index.get(initial['id'])
        # Windows can tunnel the former path's creation time on replace. The
        # uncached pre-rename observer is not the catalogue's accepted identity.
        self.assertNotEqual(current['id'],initial['id'])
        self.assertEqual(current['file_revision_sha256'],initial['file_revision_sha256'])
        self.assertEqual(old['local_source_state'],'REPLACED');self.assertEqual(old['title'],initial['title'])
        self.assertEqual(old['license'],initial['license']);self.assertEqual(old['source_ref'],initial['source_ref'])
        self.assertEqual(old['metadata']['replacement_object_id'],current['id'])
        self.assertEqual(old['metadata']['file_revision']['last_known_sha256'],initial['file_revision_sha256'])
        self.assertEqual(current['metadata']['replaced_occurrence']['object_id'],initial['id'])
        self.assertEqual(host._backend,'')

    def test_same_native_file_returning_after_missing_keeps_its_original_object(self):
        path=self.wav(side=False);initial=contract.music_catalog()[0];old_inode=path.stat().st_ino
        bridge,service=self.service();service.index.ingest([initial]);away=self.root/'temporarily-away.wav';path.rename(away)
        bridge.mediaLibraryRefresh();self.until(lambda:not service._pending and not host._library_busy)
        self.assertEqual(service.index.get(initial['id'])['local_source_state'],'MISSING')
        away.rename(path);self.assertEqual(path.stat().st_ino,old_inode)
        bridge.mediaLibraryRefresh();self.until(lambda:not service._pending and not host._library_busy)
        current=service.index.get(initial['id']);self.assertEqual(current['local_source_state'],'PRESENT')
        self.assertEqual(current['title'],initial['title']);self.assertEqual(current['license'],initial['license'])
        self.assertEqual(current['file_revision_sha256'],initial['file_revision_sha256'])

    def test_unknown_native_identity_cannot_merge_equal_bytes_or_reuse_a_path_hint(self):
        from types import SimpleNamespace
        path=self.wav(side=False);copy=self.library/'copy.wav';shutil.copyfile(path,copy)
        cache=tags.AudioMetadataCache(self.root/'unknown-native.json');native_stat=Path.stat
        def stat(target,*args,**kwargs):
            value=native_stat(target,*args,**kwargs)
            if target not in (path,copy):return value
            names=('st_dev','st_size','st_mtime_ns','st_ctime_ns','st_birthtime_ns')
            return SimpleNamespace(**{key:getattr(value,key,None) for key in names},st_ino=0)
        with patch.object(Path,'stat',stat):
            first=cache.inspect(path,force=True,object_id_hint='old-path-hint')
            second=cache.inspect(copy,force=True,object_id_hint=first['object_id'])
        self.assertEqual(first['native_identity_state'],'UNKNOWN');self.assertEqual(second['native_identity_state'],'UNKNOWN')
        self.assertNotEqual(first['object_id'],'old-path-hint');self.assertNotEqual(second['object_id'],first['object_id'])
        self.assertEqual(first['file_revision']['sha256'],second['file_revision']['sha256'])
        self.assertIn(first['object_id'],second['duplicate_object_ids'])

    def test_explicit_refresh_empty_revision_is_current_and_restoration_keeps_native_object(self):
        path=self.wav(side=False);initial=contract.music_catalog()[0];raw=path.read_bytes();old_inode=path.stat().st_ino
        bridge,service=self.service();service.index.ingest([initial]);path.write_bytes(b'')
        unseen=self.library/'unseen-empty.wav';unseen.write_bytes(b'')
        bridge.mediaLibraryRefresh();self.until(lambda:not service._pending and not host._library_busy)
        current=service.index.get(initial['id']);metadata=current['metadata']
        self.assertEqual(current['local_source_state'],'EMPTY');self.assertEqual(metadata['file_revision']['state'],'EMPTY_FILE_OBSERVED')
        self.assertEqual(current['file_revision_sha256'],hashlib.sha256(b'').hexdigest())
        self.assertNotEqual(current['file_revision_sha256'],initial['file_revision_sha256'])
        self.assertEqual(metadata['revision_history'][-1]['file_revision']['sha256'],initial['file_revision_sha256'])
        self.assertFalse(metadata['origin_verified']);self.assertEqual(host._backend,'')
        self.assertNotIn(str(unseen),{r['source'] for r in contract.music_catalog(reread=True)})
        path.write_bytes(raw);self.assertEqual(path.stat().st_ino,old_inode)
        bridge.mediaLibraryRefresh();self.until(lambda:not service._pending and not host._library_busy)
        restored=service.index.get(initial['id']);self.assertEqual(restored['local_source_state'],'PRESENT')
        self.assertEqual(restored['file_revision_sha256'],initial['file_revision_sha256'])
        self.assertTrue(any(r['file_revision']['state']=='EMPTY_FILE_OBSERVED' for r in restored['metadata']['revision_history']))

    def test_host_route_failures_account_and_plaintext_userdata_reach_current_qml(self):
        row=dict(id='owned-route-priority',kind='TV',title='<img src="https://example.invalid/title">',
            source='https://www.youtube.com/watch?v=owned',media='stream',license='<b>Declared licence</b>',source_ref='<img src="file:///not-read">')
        host.library_store(row)
        bridge=Bridge();bridge.payload=host.status_payload(live=True);window,root=self.scene(bridge,fake=True)
        display=root.findChild(QObject,'workspaceMediaProvenance')
        for expected,binary,outcome in [('MEDIA_ADAPTER_MISSING','',AssertionError('Missing adapter started')),
                ('MEDIA_ADAPTER_TIMEOUT','owned-fixture',subprocess.TimeoutExpired('owned',25))]:
            with self.subTest(route=expected):
                with patch.object(host,'which_first',return_value=binary),patch('subprocess.check_output',side_effect=outcome):
                    with self.assertRaisesRegex(RuntimeError,expected):host.play_item(row['id'])
                bridge.payload=host.status_payload(live=True);root.setProperty('statusJson',bridge.mediaStatus());self.app.processEvents()
                self.assertIn(expected,display.property('text'));self.assertNotIn('ADAPTER · STOPPED',display.property('text'))
                self.assertFalse(bridge.payload['now']['playback_route']['external_verified'])
        account=dict(row,id='owned-route-account',requires_account=True);host.library_store(account)
        with patch('subprocess.check_output',side_effect=AssertionError('Account path executed')):
            with self.assertRaisesRegex(RuntimeError,'MEDIA_ACCOUNT_REQUIRED'):host.play_item(account['id'])
        bridge.payload=host.status_payload(live=True);root.setProperty('statusJson',bridge.mediaStatus());self.app.processEvents()
        self.assertIn('ACCOUNT_REQUIRED',display.property('text'));self.assertIn('NOT_ATTEMPTED',display.property('text'))
        self.assertEqual(int(display.property('textFormat')),0)  # QTextFormat.PlainText
        self.assertIn(row['title'],display.property('text'));self.assertIn(row['license'],display.property('text'))
        self.assertIn(row['source_ref'],display.property('text'))
        # Positive playback and an ordinary stop retain decoder status when no
        # route-level failure exists; the surface must not invent a failure.
        for state in ('PLAYING','STOPPED'):
            bridge.payload['now']['playback_route']=dict(kind='DIRECT_FILE',state='SELECTED_NOT_DECODED',decoder_state=state)
            root.setProperty('statusJson',bridge.mediaStatus());self.app.processEvents()
            self.assertIn('DIRECT_FILE · '+state,display.property('text'))

    def test_explicit_empty_refresh_with_no_cache_preserves_native_and_legacy_index_history(self):
        bridge,service=self.service()
        for legacy in (False,True):
            with self.subTest(legacy=legacy):
                path=self.wav('legacy.wav' if legacy else 'native.wav',side=False)
                initial=next(r for r in contract.music_catalog() if r['source']==str(path))
                if legacy:initial=dict(initial,id='music:owned-legacy-index-id')
                service.index.ingest([initial]);path.write_bytes(b'')
                (contract.ensure_state_dir()/'music-tags-v1.json').write_text('{"version":1,"items":{}}',encoding='utf-8')
                bridge.mediaLibraryRefresh();self.until(lambda:not service._pending and not host._library_busy)
                old=service.index.get(initial['id'])
                if legacy:
                    self.assertEqual(old['local_source_state'],'REPLACED')
                    self.assertEqual(old['metadata']['file_revision']['last_known_sha256'],initial['file_revision_sha256'])
                    self.assertEqual(old['title'],initial['title']);self.assertEqual(old['license'],initial['license'])
                    current=service.index.get(old['metadata']['replacement_object_id'])
                    self.assertNotEqual(current['id'],initial['id'])
                else:
                    current=old
                    self.assertTrue(any(r['file_revision']['sha256']==initial['file_revision_sha256'] for r in current['metadata']['revision_history']))
                self.assertEqual(current['local_source_state'],'EMPTY')
                self.assertEqual(current['file_revision_sha256'],hashlib.sha256(b'').hexdigest())
                self.assertNotEqual(current['file_revision_sha256'],initial['file_revision_sha256'])
                self.assertEqual(host._backend,'')

    def test_actual_native_audio_bridge_player_and_visualisation_keep_provenance_position_and_focus(self):
        path=self.wav();self.wav('Other.wav',title='Other ',source='urn:owned:other ',side=False)
        rows=contract.music_catalog();row=next(r for r in rows if r['source']==str(path));other=next(r for r in rows if r['source']!=str(path))
        bridge,service=self.service();service.index.ingest(rows)
        audio._ensure().setAudioOutput(None)  # Real decode; no sound on user speakers.
        window,root=self.scene(bridge);root.playItem(row['id'])
        self.until(lambda:audio.status()['decoded_audio_observed'] and audio.status()['position']>.2)
        self.until(lambda:root.findChild(QObject,'workspaceMediaProvenance').property('text').find('CC0-side')>=0)
        root.forceActiveFocus();self.app.processEvents();active=window.activeFocusItem();self.assertIsNotNone(active)
        host.pause();audio.seek(.8);self.until(lambda:audio.status()['position']>=.79)
        bridge.mediaPlay(row['id']);self.until(lambda:not service._pending and audio.status()['position']>=.79)
        current=host.status_payload(live=True)
        self.assertEqual(current['now']['id'],row['id']);self.assertEqual(current['now']['license'],'CC0-side')
        self.assertEqual(current['now']['source_ref'],'urn:owned:side:a');self.assertEqual(current['now']['playback_route']['kind'],'DIRECT_FILE')
        self.assertFalse(current['now']['playback_route']['external_verified'])
        self.assertEqual(current['now']['playback_route']['output_state'],'DISCONNECTED')
        self.assertIs(window.activeFocusItem(),active)
        bridge.mediaPlay(other['id']);self.until(lambda:not service._pending and (host._item or {}).get('id')==other['id'])
        current=host.status_payload(live=True);self.assertLess(current['position'],.5)
        self.assertEqual(current['now']['license'],'CC0-local');self.assertNotEqual(current['now']['source_ref'],row['source_ref'])
        self.assertIs(window.activeFocusItem(),active)
        self.budget.check_budget()

    def test_cliamp_status_preserves_selected_metadata_with_separate_decoder_report(self):
        self.wav();row=contract.music_catalog()[0]
        with patch.multiple(host,_item=row,_backend='cliamp'),patch.object(host,'_cached_cliamp',return_value=dict(state='paused',position=1,
                track=dict(title='Decoder text',artist='Decoder artist',path=row['source']))):
            current=host.status_payload(live=False)['now']
        self.assertEqual((current['id'],current['title'],current['license'],current['source_ref']),(row['id'],row['title'],row['license'],row['source_ref']))
        self.assertEqual(current['metadata'],row['metadata']);self.assertEqual(current['decoder_metadata']['title'],'Decoder text')

    def test_controlled_missing_adapter_timeout_and_account_paths_never_claim_external_playback(self):
        row=dict(id='owned-adapter',kind='TV',title='Owned unavailable adapter',source='https://www.youtube.com/watch?v=owned',media='stream',license='Declared only')
        host.library_store(row)
        with patch.object(host,'which_first',return_value=''),patch('subprocess.check_output',side_effect=AssertionError('Missing adapter started')):
            with self.assertRaisesRegex(RuntimeError,'MEDIA_ADAPTER_MISSING'):host.play_item(row['id'])
        self.assertEqual(host.status_payload(live=True)['now']['playback_route']['state'],'ADAPTER_UNAVAILABLE')
        with patch.object(host,'which_first',return_value='owned-adapter-fixture'),patch('subprocess.check_output',side_effect=subprocess.TimeoutExpired('owned',25)):
            with self.assertRaisesRegex(RuntimeError,'MEDIA_ADAPTER_TIMEOUT'):host.play_item(row['id'])
        state=host.status_payload(live=True);self.assertEqual(state['now']['playback_route']['state'],'ADAPTER_TIMEOUT');self.assertFalse(state['playing'])
        account=dict(row,id='owned-account',requires_account=True);host.library_store(account)
        with patch('subprocess.check_output',side_effect=AssertionError('Account path executed')):
            with self.assertRaisesRegex(RuntimeError,'MEDIA_ACCOUNT_REQUIRED'):host.play_item(account['id'])
        state=host.status_payload(live=True);self.assertEqual(state['now']['playback_route']['kind'],'ACCOUNT_REQUIRED')
        self.assertFalse(state['now']['playback_route']['external_verified']);self.assertEqual(state['position'],0)

    def test_cliamp_unexpected_file_never_inherits_selected_provenance(self):
        self.wav();row=contract.music_catalog()[0];other=str(self.library/'Unknown.wav')
        with patch.multiple(host,_item=row,_backend='cliamp'),patch.object(host,'_cached_cliamp',return_value=dict(state='playing',position=1,
                track=dict(title='Unknown track',path=other))):
            current=host.status_payload(live=False)['now']
        self.assertEqual(current['source'],row['source']);self.assertNotEqual(current['source'],other)
        self.assertEqual(current['decoder_metadata']['path'],other);self.assertTrue(current['decoder_source_mismatch'])
        self.assertEqual(current['playback_route']['decoder_state'],'SOURCE_MISMATCH')

    def test_actual_qml_controlled_decoder_timeout_retry_and_switch_preserve_active_surface(self):
        bridge=Bridge();bridge.payload['now'].update(id='owned-local',source=str(self.library/'owned.mp4'),media='file',title='Local data',source_ref='urn:owned:video',license='CC0')
        bridge.payload['position']=1.2;bridge.payload['now']['playback_route']=dict(kind='DIRECT_FILE',state='SELECTED_NOT_DECODED')
        window,root=self.scene(bridge,fake=True);player=root.findChild(QObject,'mediaVideoPlayer')
        root.setProperty('statusJson',bridge.mediaStatus());self.app.processEvents();root.syncPlayer()
        player.setProperty('duration',3000);player.setProperty('mediaStatus',2);root.playWhenReady()
        self.assertEqual(player.property('position'),1200)
        root.forceActiveFocus();self.app.processEvents();active=window.activeFocusItem()
        player.errorOccurred.emit(1,'Owned synthetic decoder error')
        self.assertEqual(root.property('playerFailureCode'),'DECODER_ERROR');self.assertIs(window.activeFocusItem(),active)
        player.setProperty('error',0);player.setProperty('mediaStatus',1);root.setProperty('playerStartedAt',1);root.setProperty('playerLastFrameAt',0)
        root.watchPlayer();self.assertEqual(root.property('playerFailureCode'),'TIMEOUT');self.assertIs(window.activeFocusItem(),active)
        bridge.payload.update(position=0,playback_generation=2);bridge.payload['now']=dict(id='other-target',source=str(self.library/'other.mp4'),media='file',title='Other target')
        root.setProperty('statusJson',bridge.mediaStatus());self.app.processEvents();root.syncPlayer()
        self.assertEqual(root.property('playerResumePosition'),0);self.assertEqual(root.property('playerFailureCode'),'')
        self.assertNotIn('CC0',root.findChild(QObject,'workspaceMediaProvenance').property('text'));self.assertIs(window.activeFocusItem(),active)


if __name__=='__main__':unittest.main()
