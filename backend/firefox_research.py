"""Firefox-selected page material to the existing data-only research journal.

No fetching, page navigation, model, shell target, credentials or background job.
Firefox's allowed_extensions manifest limits browser callers. A local caller can
still submit data; this protocol never confers execution authority.
"""
from __future__ import annotations
import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import struct
import sys
from backend import research_workbench as wb

EXTENSION_ID='gg-research-export@goldgoblins.local'
HOST_NAME='se.goldgoblins.research_export'
SCHEMA='gg.firefox.selected-links.v1'
MAX_FRAME=256*1024
MAX_REPLY=64*1024

def _text(x,n):
    if not isinstance(x,str) or len(x)>n or '\0' in x:raise ValueError('EXPORT_TEXT_INVALID')
    # Existing text scrubbing can consume surrounding punctuation on a later
    # pass. Stabilize each value before binding the structured export revision.
    for _ in range(4):
        clean=wb._redact(x)
        if clean==x:return clean if len(clean)<=n else '[REDACTED]'
        x=clean
    return '[REDACTED]'

def _integer(x,maximum=10**9):
    if type(x) is not int or not 0<=x<=maximum:raise ValueError('EXPORT_COUNT_INVALID')
    return x

def validate(value):
    if not isinstance(value,dict) or set(value)!={'schema','export_id','page','coverage','links'} or value['schema']!=SCHEMA:
        raise ValueError('EXPORT_SCHEMA_INVALID')
    export_id=_text(value['export_id'],64)
    if not re.fullmatch('[a-f0-9-]{36}',export_id):raise ValueError('EXPORT_ID_INVALID')
    page=value['page']
    if not isinstance(page,dict) or set(page)!={'url','title','captured_at'}:raise ValueError('EXPORT_PAGE_INVALID')
    wb._url(page['url'])
    page=dict(url=_text(page['url'],2048),title=_text(page['title'],200),captured_at=_text(page['captured_at'],80))
    instant=datetime.fromisoformat(page['captured_at'].replace('Z','+00:00'))
    if instant.tzinfo is None:raise ValueError('EXPORT_TIMEZONE_REQUIRED')
    c=value['coverage']
    expected={'mode','region','examined_nodes','found_links','selected_links','node_budget','link_budget','page_budget','scroll_window','truncated','dynamic_list','notes'}
    if not isinstance(c,dict) or set(c)!=expected:raise ValueError('EXPORT_COVERAGE_INVALID')
    if c['mode'] not in {'VIEWPORT','SELECTION','REGION'} or c['page_budget']!=1:raise ValueError('EXPORT_SCOPE_INVALID')
    for k in ('examined_nodes','found_links','selected_links','node_budget','link_budget'):_integer(c[k])
    if not 1<=c['node_budget']<=5000 or not 1<=c['link_budget']<=512 or c['examined_nodes']>c['node_budget'] or c['found_links']>c['link_budget']:
        raise ValueError('EXPORT_BUDGET_INVALID')
    if type(c['truncated']) is not bool or type(c['dynamic_list']) is not bool:raise ValueError('EXPORT_COVERAGE_INVALID')
    w=c['scroll_window']
    if not isinstance(w,list) or len(w)!=5:raise ValueError('EXPORT_SCROLL_INVALID')
    for n in w:_integer(n)
    if not isinstance(c['notes'],list) or len(c['notes'])>12:raise ValueError('EXPORT_NOTES_INVALID')
    c={**c,'region':_text(c['region'],300),'notes':[_text(x,300) for x in c['notes']]}
    links=value['links']
    if not isinstance(links,list) or not 1<=len(links)<=512 or len(links)!=c['selected_links'] or len(links)>c['found_links']:
        raise ValueError('EXPORT_LINK_COUNT_INVALID')
    clean=[]
    for row in links:
        if not isinstance(row,dict) or set(row)!={'url','label','read_status','image_status','error'}:raise ValueError('EXPORT_LINK_INVALID')
        # A browser link snapshot never proves that its destination was read.
        if row['read_status']!='NOT_READ' or row['image_status']!='NOT_CAPTURED' or row['error'] is not None:
            raise ValueError('EXPORT_DESTINATION_NOT_READ')
        wb._url(row['url'])
        clean.append(dict(url=_text(row['url'],2048),label=_text(row['label'],240),read_status='NOT_READ',image_status='NOT_CAPTURED',error=None))
    result=dict(schema=SCHEMA,export_id=export_id,page=page,coverage=c,links=clean)
    if result!=value:
        note='Viss exporterad text har maskerats; originalvärden har inte sparats.'
        if note not in c['notes']:
            if len(c['notes'])>=12:raise ValueError('EXPORT_NOTES_LIMIT_AFTER_REDACTION')
            c['notes'].append(note)
    body=json.dumps(result,ensure_ascii=False,sort_keys=True,separators=(',',':'))
    if len(body.encode('utf-8'))>MAX_FRAME:raise ValueError('EXPORT_FRAME_TOO_LARGE')
    return result,body

def receive(value):
    value,body=validate(value)
    session='firefox-export:'+value['export_id']
    version=hashlib.sha256(body.encode('utf-8')).hexdigest()
    # Reuse an exact retained import on a repeated delivery, never its title.
    with wb._db(write=True) as db:
        db.execute("CREATE UNIQUE INDEX IF NOT EXISTS wb_firefox_single_export ON wb_observations(session) WHERE session GLOB 'firefox-export:*'")
        old=db.execute('SELECT id,version,body,source FROM wb_observations WHERE session=? ORDER BY rowid LIMIT 2',(session,)).fetchall()
    if old:
        if len(old)!=1 or old[0]['version']!=version or old[0]['source']!=value['page']['url'] or wb.desk._sha(old[0]['body'])!=version:raise ValueError('EXPORT_ID_CONTENT_CHANGED')
        return dict(status='ALREADY_IMPORTED',observation_id=old[0]['id'],session=session,automatic_execution=False)
    batch=wb.create_batch('Firefox: '+value['page']['title'],[
        dict(url=row['url'],discovery_anchor=value['page']['url']) for row in value['links']])
    try:
        observation=wb.observe(session,value['page']['url'],body,title='Firefoxexport: '+value['page']['title'],content_format='JSON',
            provenance={'read_at':value['page']['captured_at'],'collection':{
                'extent':value['coverage']['region']+'; '+str(value['coverage']['selected_links'])+'/'+str(value['coverage']['found_links'])+
                    ' valda länkreferenser; scrollfönster '+','.join(map(str,value['coverage']['scroll_window']))+
                    ('; AVKAPAD' if value['coverage']['truncated'] else '; begränsat sidutdrag')+'; destinationer olästa',
                'limits':{'nodes':value['coverage']['node_budget'],'links':value['coverage']['link_budget'],'pages':1},
                'omissions':value['coverage']['notes'],'access_gaps':['Destination text, sublinks, images and video have not been read or captured.']}})
    except sqlite3.IntegrityError:
        with wb._db() as db:
            old=db.execute('SELECT id,version,body,source FROM wb_observations WHERE session=?',(session,)).fetchone()
        if old is not None and old['version']==version and old['source']==value['page']['url'] and wb.desk._sha(old['body'])==version:
            return dict(status='ALREADY_IMPORTED',observation_id=old['id'],session=session,automatic_execution=False)
        raise ValueError('EXPORT_ID_CONTENT_CHANGED') from None
    except (ValueError,OSError,sqlite3.Error):
        # A newly created queue is PAUSED; an existing queue keeps its state.
        return dict(status='INCOMPLETE',reason='EXPORT_JOURNAL_NOT_SAVED',batch_id=batch['batch_id'],automatic_execution=False)
    with wb._db() as db:
        state=db.execute('SELECT state FROM wb_batches WHERE id=?',(batch['batch_id'],)).fetchone()['state']
    return dict(status='IMPORTED',batch_id=batch['batch_id'],observation_id=observation['observation_id'],session=session,
                selected=len(value['links']),unique=batch['unique'],queue_state=state,automatic_execution=False)

def _read_exact(stream,n):
    data=bytearray()
    while len(data)<n:
        part=stream.read(n-len(data))
        if not part:raise ValueError('EXPORT_FRAME_TRUNCATED')
        data.extend(part)
    return bytes(data)

def read_frame(stream):
    header=stream.read(4)
    if not header:return None
    if len(header)!=4:raise ValueError('EXPORT_FRAME_TRUNCATED')
    size=struct.unpack('=I',header)[0]
    if not 1<=size<=MAX_FRAME:raise ValueError('EXPORT_FRAME_LIMIT')
    def pairs(items):
        result={}
        for key,value in items:
            if key in result:raise ValueError('EXPORT_DUPLICATE_KEY')
            result[key]=value
        return result
    return json.loads(_read_exact(stream,size).decode('utf-8'),object_pairs_hook=pairs,
        parse_constant=lambda _:(_ for _ in ()).throw(ValueError('EXPORT_JSON_INVALID')))

def write_frame(stream,value):
    data=json.dumps(value,ensure_ascii=False,separators=(',',':')).encode('utf-8')
    if len(data)>MAX_REPLY:raise ValueError('EXPORT_REPLY_LIMIT')
    stream.write(struct.pack('=I',len(data))+data);stream.flush()

def serve(source,destination):
    # sendNativeMessage starts a finite one-message host; no daemon is created.
    try:
        request=read_frame(source)
        if request is None:return 0
        result=receive(request)
    except (ValueError,TypeError,KeyError,UnicodeError,OSError,RecursionError,sqlite3.Error):
        result=dict(status='ERROR',reason='INVALID_OR_UNAVAILABLE_EXPORT',automatic_execution=False)
    write_frame(destination,result)
    return 0 if result['status'] in {'IMPORTED','ALREADY_IMPORTED'} else 2

def host_manifest(launcher):
    launcher=Path(launcher)
    if not launcher.is_absolute():raise ValueError('ABSOLUTE_LAUNCHER_REQUIRED')
    return dict(name=HOST_NAME,description='Selected Firefox links to GG RESEARCH',path=str(launcher),type='stdio',allowed_extensions=[EXTENSION_ID])

def setup(directory,*,register=False):
    directory=Path(directory).resolve();directory.mkdir(parents=True,exist_ok=True)
    project=Path(__file__).resolve().parents[1]
    # The shipped ASCII cmd wrapper uses %~dp0, preserving Unicode install paths.
    # Host manifests contain an absolute path and no additional shell arguments.
    launcher=project/'gg-firefox-native.cmd'
    if not launcher.is_file():raise ValueError('NATIVE_LAUNCHER_MISSING')
    manifest=directory/(HOST_NAME+'.json')
    import tempfile
    fd,temporary=tempfile.mkstemp(prefix='.gg-firefox-',suffix='.tmp',dir=directory)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as output:
            output.write(json.dumps(host_manifest(launcher),indent=2)+'\n');output.flush();os.fsync(output.fileno())
        os.replace(temporary,manifest)
    finally:
        if os.path.exists(temporary):os.unlink(temporary)
    if register:
        if os.name!='nt':raise ValueError('WINDOWS_REGISTRATION_REQUIRED')
        import winreg
        path='Software\\Mozilla\\NativeMessagingHosts\\'+HOST_NAME
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,path) as key:previous=winreg.QueryValueEx(key,'')[0]
        except FileNotFoundError:previous=None
        if previous is not None and Path(previous).resolve()!=manifest.resolve():raise ValueError('HOST_REGISTERED_ELSEWHERE')
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,path) as key:
            winreg.SetValueEx(key,'',0,winreg.REG_SZ,str(manifest))
    return dict(status='REGISTERED' if register else 'PREPARED',manifest=str(manifest),extension=str(project/'integrations/firefox-research'),registered=register)

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='operation',required=True)
    sub.add_parser('host');s=sub.add_parser('setup');s.add_argument('--directory',type=Path,required=True);s.add_argument('--register',action='store_true')
    args=parser.parse_args(argv)
    if args.operation=='host':
        if os.name=='nt':
            import msvcrt
            msvcrt.setmode(sys.stdin.fileno(),os.O_BINARY);msvcrt.setmode(sys.stdout.fileno(),os.O_BINARY)
        return serve(sys.stdin.buffer,sys.stdout.buffer)
    print(json.dumps(setup(args.directory,register=args.register),ensure_ascii=False));return 0
