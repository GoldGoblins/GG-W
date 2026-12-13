"""Exact local-vault project context in the existing private Research store.

Original mounted folders remain canonical. File IDs prove continuity where
available; paths/names/content are not identity proofs. Source writes, remote
fetching, scheduling, agents and model execution are outside this module.
"""
from __future__ import annotations
import base64
from contextlib import contextmanager
import hashlib,json,os,re,stat,time,uuid
from pathlib import Path,PurePosixPath
from urllib.parse import unquote,urlsplit
from backend import data_vault as vault,research_desk as desk

SCHEMA='gg.vault-context.v1'
MAX_CONTEXTS=32
MAX_VERSIONS=512
MAX_METADATA_BYTES=8*1024*1024
MAX_ANCHORS=128
ROLES={'INSTRUCTIONS','STYLE','EXAMPLE','REQUIREMENT','DELIVERY','MEMORY','SOURCE'}

def result(status,**values):return dict(schema=SCHEMA,status=status,action_authority='NONE',network='NONE',model_calls=0,**values)
def digest(raw):return hashlib.sha256(raw).hexdigest()
def ident(path):
    info=vault._entry(path)
    if not info.st_ino:raise ValueError('VAULT_FILE_ID_UNAVAILABLE')
    # NTFS IDs can exceed signed64 and JavaScript's exact integer range.
    # Preserve the actual native identity through Qt/JSON as decimal strings.
    return [str(info.st_dev),str(info.st_ino)]
def text(value,limit,code,empty=False):
    if not isinstance(value,str) or len(value)>limit or '\0' in value or not empty and not value.strip():raise ValueError(code)
    return value

@contextmanager
def database():
    with desk._LOCK,desk._db() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS vault_context_revisions(
            id TEXT PRIMARY KEY,context_id TEXT NOT NULL,previous_id TEXT NOT NULL,
            body TEXT NOT NULL,created TEXT NOT NULL)""")
        yield db

def heads(db):
    rows=[dict(r) for r in db.execute('SELECT * FROM vault_context_revisions ORDER BY rowid')]
    previous={r['previous_id'] for r in rows}
    return {r['context_id']:{**r,'body':json.loads(r['body'])} for r in rows if r['id'] not in previous}
def load(db,context_id):
    record=heads(db).get(context_id)
    if record is None:raise ValueError('VAULT_CONTEXT_NOT_FOUND')
    return record
def append(db,body,previous=''):
    if db.execute('SELECT count(*) FROM vault_context_revisions').fetchone()[0]>=MAX_VERSIONS:raise ValueError('VAULT_CONTEXT_HISTORY_LIMIT')
    raw=json.dumps(body,ensure_ascii=False,separators=(',',':'),allow_nan=False)
    if len(raw.encode('utf-8'))>512*1024:raise ValueError('VAULT_CONTEXT_SIZE_LIMIT')
    used=db.execute('SELECT coalesce(sum(length(cast(body as blob))),0) FROM vault_context_revisions').fetchone()[0]
    if used+len(raw.encode('utf-8'))>MAX_METADATA_BYTES:raise ValueError('VAULT_CONTEXT_STORAGE_LIMIT')
    record=dict(id='vault-revision-'+uuid.uuid4().hex,context_id=body['id'],previous_id=previous,body=body,created=desk._now())
    db.execute('INSERT INTO vault_context_revisions VALUES(?,?,?,?,?)',(record['id'],body['id'],previous,raw,record['created']))
    return record

def scope(entries,body):
    original=body['root'];key=original['branch']
    if key not in entries:raise ValueError('VAULT_MOUNT_MISSING')
    try:root=vault._resolve(entries,key,original['folder'],stat.S_ISDIR)
    except (OSError,ValueError):raise ValueError('VAULT_PROJECT_FOLDER_UNAVAILABLE') from None
    if ident(root)!=original['identity']:raise ValueError('VAULT_PROJECT_FOLDER_CHANGED')
    local={**entries,'folder-vault-context':(body['title'],root,None)}
    return local,'folder-vault-context',root

def canvas(body):
    try:value=json.loads(body)
    except ValueError:raise ValueError('VAULT_CANVAS_INVALID') from None
    if not isinstance(value,dict) or not isinstance(value.get('nodes'),list) or not isinstance(value.get('edges',[]),list) or len(value['nodes'])>512 or len(value.get('edges',[]))>1024:raise ValueError('VAULT_CANVAS_INVALID')
    ids=[]
    for node in value['nodes']:
        if not isinstance(node,dict) or not isinstance(node.get('id'),str) or not node['id'] or len(node['id'])>160:raise ValueError('VAULT_CANVAS_NODE_INVALID')
        ids.append(node['id'])
    if len(ids)!=len(set(ids)):raise ValueError('VAULT_CANVAS_NODE_AMBIGUOUS')
    edgeids=[]
    for edge in value.get('edges',[]):
        if not isinstance(edge,dict) or not isinstance(edge.get('id'),str) or edge.get('fromNode') not in ids or edge.get('toNode') not in ids:raise ValueError('VAULT_CANVAS_EDGE_INVALID')
        edgeids.append(edge['id'])
    if len(edgeids)!=len(set(edgeids)):raise ValueError('VAULT_CANVAS_EDGE_AMBIGUOUS')
    return value

def targets(body,suffix):
    if suffix=='.canvas':
        return [dict(kind='CANVAS',target=n['id'],label=str(n.get('text') or n.get('file') or n.get('label') or n['id'])[:240],start=0,end=len(body),node=n) for n in canvas(body)['nodes']]
    lines=body.splitlines(keepends=True);offset=0;output=[];fence=None;path=[]
    for index,line in enumerate(lines):
        stripped=line.rstrip('\r\n')
        marker=re.match(r'^\s{0,3}(`{3,}|~{3,})',stripped)
        if marker:
            token=marker[1][0]
            if fence==token:fence=None
            elif fence is None:fence=token
            offset+=len(line);continue
        if fence:offset+=len(line);continue
        heading=re.match(r'^\s{0,3}(#{1,6})\s+(.+?)\s*$',stripped)
        setext=index+1<len(lines) and re.fullmatch(r'\s{0,3}(=+|-+)\s*',lines[index+1].rstrip('\r\n'))
        if heading or setext and stripped.strip():
            level=len(heading[1]) if heading else 1 if '=' in lines[index+1] else 2
            label=re.sub(r'\s+#+\s*$','',heading[2]) if heading else stripped.strip();path=[p for p in path if p[0]<level]+[(level,label)]
            slug=re.sub(r'[^\w-]','',re.sub(r'\s+','-',label.lower()))
            qualified='#'.join(p[1] for p in path)
            output.append(dict(kind='HEADING',target=qualified,path=qualified,heading=label,slug=slug,label=label,start=offset,end=offset+len(stripped),level=level))
        block=re.search(r'(?:^|\s)\^([A-Za-z0-9-]+)\s*$',stripped)
        if block:
            first=index
            while first>0 and lines[first-1].strip():first-=1
            start=sum(len(v) for v in lines[:first])
            output.append(dict(kind='BLOCK',target=block[1],label=block[1],start=start,end=offset+len(stripped)))
        offset+=len(line)
    for i,item in enumerate(output):
        if item['kind']=='HEADING':
            item['end']=next((later['start'] for later in output[i+1:] if later['kind']=='HEADING' and later['level']<=item['level']),len(body))
    return output

def select(document,selector):
    if selector is None:selector=dict(kind='FILE',target='')
    if not isinstance(selector,dict) or set(selector)!={'kind','target'}:raise ValueError('VAULT_SELECTOR_INVALID')
    kind,value=selector['kind'],text(selector['target'],240,'VAULT_SELECTOR_INVALID',True)
    if kind=='FILE' and value=='':return dict(kind=kind,target=value,start=0,end=len(document.get('text','')))
    if kind not in {'HEADING','BLOCK','CANVAS'} or 'text' not in document:raise ValueError('VAULT_SELECTOR_INVALID')
    choices=[v for v in targets(document['text'],Path(document['source']).suffix.lower()) if v['kind']==kind and (v['target']==value or v.get('path')==value or kind=='HEADING' and (v.get('heading')==value or v.get('slug')==value))]
    if len(choices)>1:raise ValueError('VAULT_TARGET_AMBIGUOUS')
    if not choices:raise ValueError('VAULT_TARGET_REMOVED')
    return choices[0]

def links(body,suffix):
    output={}
    if suffix=='.canvas':
        for node in canvas(body)['nodes']:
            if node.get('type')=='file' and isinstance(node.get('file'),str):
                target=node['file']+str(node.get('subpath',''));output[(node['id'],target)]=dict(path=node['file'],fragment=str(node.get('subpath','')).lstrip('#'),wiki=True,label=node.get('label') or node['file'],node_id=node['id'],alias=node.get('label',''))
        return list(output.values())
    pattern=re.compile(r'(!?)\[\[([^\]\n]+)\]\]|(!?)\[([^\]\n]+)\]\(([^)\n]+)\)')
    for match in pattern.finditer(body):
        image,wiki,mdimage,label,target=match.groups()
        if wiki:
            target,_,alias=wiki.partition('|');label=alias or target;image=bool(image)
        else:alias=label;image=bool(mdimage);target=target.strip().strip('<>')
        parsed=urlsplit(target)
        if parsed.scheme or parsed.netloc:continue
        path=unquote(parsed.path);fragment=unquote(parsed.fragment)
        if path.startswith('/') or ':' in path or '\\' in path:continue
        item=dict(path=path,fragment=fragment,wiki=bool(wiki),label=label or target,alias=alias,image=image)
        output.setdefault((path,fragment,bool(image)),item)
        if len(output)>=128:break
    return list(output.values())

def resolve_link(entries,branch,current,item):
    if not isinstance(item,dict):raise ValueError('VAULT_LINK_INVALID')
    path=item.get('path','');fragment=item.get('fragment','')
    destination=current if path=='' else vault.follow_link(entries,branch,current,path,bool(item.get('wiki')))
    document=read_stable(entries,branch,destination)
    selector=dict(kind='BLOCK' if fragment.startswith('^') else 'CANVAS' if destination.lower().endswith('.canvas') else 'HEADING',target=fragment[1:] if fragment.startswith('^') else fragment) if fragment else dict(kind='FILE',target='')
    selected=select(document,selector)
    return dict(path=destination,document=document,selection=selected,alias=item.get('alias',''))

def read_stable(entries,branch,path):
    absolute=vault._resolve(entries,branch,path);before=vault._entry(absolute)
    if stat.S_ISDIR(before.st_mode):
        listing=vault.list_folder(entries,branch,path)
        return dict(source=str(absolute),directory=absolute.as_uri(),label=absolute.name,kind='DIRECTORY',editable=False,
            revision=digest(json.dumps(listing,sort_keys=True,ensure_ascii=False).encode()),file_identity=ident(absolute),rows=listing['rows'],links=[],targets=[])
    if not stat.S_ISREG(before.st_mode):raise ValueError('VAULT_SOURCE_TYPE_UNSUPPORTED')
    document=vault.read_file(entries,branch,path)
    if absolute.suffix.lower() in {'.png','.jpg','.jpeg','.webp'}:
        from PIL import Image
        import io
        fd=vault.secure_open(absolute,os.O_RDONLY|vault.NOFOLLOW|vault.CLOEXEC|vault.NONBLOCK)
        with os.fdopen(fd,'rb') as stream:raw=stream.read(8*1024*1024+1)
        if len(raw)>8*1024*1024:raise ValueError('VAULT_IMAGE_SIZE_LIMIT')
        with Image.open(io.BytesIO(raw)) as image:
            if image.width*image.height>8_000_000 or image.format not in {'PNG','JPEG','WEBP'}:raise ValueError('VAULT_IMAGE_FORMAT_OR_PIXEL_LIMIT')
            mime=Image.MIME[image.format];image.verify()
        document.update(revision=digest(raw),image_url='data:'+mime+';base64,'+base64.b64encode(raw).decode('ascii'),editable=False)
    after=vault._entry(absolute)
    if (before.st_dev,before.st_ino,before.st_mtime_ns,before.st_size)!=(after.st_dev,after.st_ino,after.st_mtime_ns,after.st_size):raise ValueError('VAULT_SOURCE_CHANGED_DURING_READ')
    document['file_identity']=ident(absolute)
    if 'text' in document:
        document['targets']=targets(document['text'],absolute.suffix.lower());document['links']=links(document['text'],absolute.suffix.lower())
    return document

def locate(entries,body,anchor):
    local,key,root=scope(entries,body)
    try:
        direct=vault._resolve(local,key,anchor['path'])
        if ident(direct)==anchor['file_identity']:return local,key,anchor['path']
        raise ValueError('VAULT_SOURCE_IDENTITY_UNKNOWN')
    except (FileNotFoundError,ValueError):pass
    found=[];count=0;start=time.monotonic()
    for folder,children,files in os.walk(root):
        count+=len(files)+len(children)
        if count>4096 or time.monotonic()-start>.25:raise ValueError('VAULT_MOVE_LOOKUP_LIMIT')
        children[:]=[n for n in children if vault._visible(n) and not vault._is_reparse(Path(folder)/n)]
        for name in files+children:
            if not vault._visible(name):continue
            candidate=Path(folder)/name
            try:
                if ident(candidate)==anchor['file_identity']:
                    relative=candidate.relative_to(root).as_posix();vault._resolve(local,key,relative);found.append(relative)
            except (OSError,ValueError):continue
    if len(found)>1:raise ValueError('VAULT_FILE_ID_AMBIGUOUS')
    if not found:raise ValueError('VAULT_SOURCE_MISSING_OR_UNKNOWN')
    return local,key,found[0]

def inspect(entries,body,anchor,full=True):
    try:
        local,key,path=locate(entries,body,anchor);document=read_stable(local,key,path);selected=select(document,anchor['selector'])
        state='CURRENT' if document.get('revision')==anchor['source_revision'] else 'CHANGED'
        position=anchor.get('position');position_state='CURRENT' if position and position['revision']==document.get('revision') else 'UNKNOWN'
        if not full:
            document={k:document[k] for k in ('source','label','revision','kind') if k in document}
            selected={k:selected[k] for k in ('kind','target','label','start','end') if k in selected}
        return dict(id=anchor['id'],path=path,canonical_file=document['source'],state=state,document=document,selection=selected,
            source_branch=body['root']['branch'],source_path=(PurePosixPath(body['root']['folder'])/path).as_posix(),
            position=position['value'] if position_state=='CURRENT' else None,position_state=position_state,moved=path!=anchor['path'],alias=anchor['alias'],role=anchor['role'])
    except (OSError,ValueError,KeyError) as exc:
        return dict(id=anchor['id'],path=anchor.get('path',''),selector=anchor.get('selector'),state='UNKNOWN',reason=str(exc),alias=anchor.get('alias',''),role=anchor.get('role','SOURCE'),repair_available=True)

def view(entries,record):
    body=record['body'];current=[inspect(entries,body,a,full=False) for a in body['anchors']];byid={a['id']:a for a in current};summaries=[]
    for summary in body['summaries']:
        states=[byid.get(ref['anchor_id'],{}).get('state','UNKNOWN') for ref in summary['sources']]
        same=all(byid.get(ref['anchor_id'],{}).get('document',{}).get('revision')==ref['revision'] for ref in summary['sources'])
        state='UNKNOWN' if 'UNKNOWN' in states else 'CURRENT' if same else 'NEEDS_REVIEW'
        summaries.append(dict(summary,state=state,verified=False))
    try:_,_,root=scope(entries,body);rootstate='CURRENT';rootpath=str(root)
    except (ValueError,OSError) as exc:rootstate='UNKNOWN';rootpath=''
    return result('VAULT_CONTEXT',context_id=body['id'],head=record['id'],project_id=body['project_id'],title=body['title'],
        folder=rootpath,folder_state=rootstate,anchors=current,summaries=summaries,tasks=body['tasks'],revision_history='IMMUTABLE')

def controlled_save(entries,path,previous_identity,previous_revision,document):
    """An observed app save can transfer identity across its atomic replace.

    This records an already completed source effect; it creates no write right.
    An external atomic replacement has no such proof and remains UNKNOWN.
    """
    if not (desk.ROOT/desk.DB_NAME).is_file():return 0
    updated=0
    with database() as db:
        db.execute('BEGIN IMMEDIATE')
        for record in heads(db).values():
            body=record['body']
            try:_,_,root=scope(entries,body)
            except (OSError,ValueError):continue
            changed=False
            for anchor in body['anchors']:
                if anchor['file_identity']==previous_identity and path.is_relative_to(root):
                    old=root.joinpath(*PurePosixPath(anchor['path']).parts)
                    try:another_original=old!=path and ident(old)==previous_identity
                    except (OSError,ValueError):another_original=False
                    if another_original:continue
                    anchor['file_identity']=document['file_identity'];anchor['path']=path.relative_to(root).as_posix()
                    anchor['identity_basis']='OBSERVED_APP_ATOMIC_SAVE';changed=True
            if changed:append(db,body,record['id']);updated+=1
    return updated

def validate_import(entries,db,bundle):
    if not isinstance(bundle,dict) or bundle.get('schema')!=SCHEMA or not isinstance(bundle.get('body'),dict):raise ValueError('VAULT_IMPORT_INVALID')
    body=json.loads(json.dumps(bundle['body']))
    if set(body)!={'id','project_id','title','root','anchors','summaries','tasks'} or not re.fullmatch(r'vault-project-[a-f0-9]{32}',str(body['id'])):raise ValueError('VAULT_IMPORT_INVALID')
    text(body['title'],160,'VAULT_TITLE_REQUIRED');scope(entries,body)
    if not db.execute('SELECT 1 FROM projects WHERE id=?',(body['project_id'],)).fetchone():raise ValueError('VAULT_PROJECT_REQUIRED')
    if not isinstance(body['anchors'],list) or len(body['anchors'])>MAX_ANCHORS or not isinstance(body['summaries'],list) or len(body['summaries'])>64 or not isinstance(body['tasks'],list) or len(body['tasks'])>64:raise ValueError('VAULT_IMPORT_LIMIT')
    ids=[]
    for anchor in body['anchors']:
        if not isinstance(anchor,dict) or not re.fullmatch(r'vault-node-[a-f0-9]{32}',str(anchor.get('id'))) or anchor.get('role') not in ROLES:raise ValueError('VAULT_IMPORT_ANCHOR_INVALID')
        text(anchor.get('alias'),240,'VAULT_ALIAS_INVALID');text(anchor.get('source_revision'),64,'VAULT_REVISION_INVALID')
        current=inspect(entries,body,anchor)
        if current['state'] not in {'CURRENT','CHANGED'}:raise ValueError('VAULT_IMPORT_SOURCE_UNAVAILABLE')
        ids.append(anchor['id'])
    if len(ids)!=len(set(ids)):raise ValueError('VAULT_IMPORT_NODE_AMBIGUOUS')
    for summary in body['summaries']:
        if not isinstance(summary,dict) or not re.fullmatch(r'vault-summary-[a-f0-9]{32}',str(summary.get('id'))) or not isinstance(summary.get('sources'),list) or not summary['sources'] or len(summary['sources'])>16:raise ValueError('VAULT_IMPORT_SUMMARY_INVALID')
        text(summary.get('text'),4000,'VAULT_SUMMARY_REQUIRED')
        if any(not isinstance(ref,dict) or ref.get('anchor_id') not in ids or not re.fullmatch('[a-f0-9]{64}',str(ref.get('revision'))) for ref in summary['sources']):raise ValueError('VAULT_IMPORT_SUMMARY_INVALID')
    for task in body['tasks']:
        if not isinstance(task,dict) or not db.execute('SELECT 1 FROM tasks WHERE id=? AND project_id=?',(task.get('id'),body['project_id'])).fetchone():raise ValueError('VAULT_TASK_PROJECT_MISMATCH')
        text(task.get('review_point'),500,'VAULT_REVIEW_POINT_REQUIRED');text(task.get('recurrence'),240,'VAULT_RECURRENCE_REQUIRED')
    for source in bundle.get('canvases',[]):
        refs=source.get('anchor_ids',[source.get('anchor_id')])
        if not isinstance(refs,list) or not refs or len(refs)>MAX_ANCHORS or len(refs)!=len(set(refs)):raise ValueError('VAULT_IMPORT_CANVAS_REFERENCES_INVALID')
        shared_identity=None
        for node_id in refs:
            anchor=next((a for a in body['anchors'] if a['id']==node_id),None)
            current=inspect(entries,body,anchor) if anchor else {}
            document=current.get('document',{})
            if document.get('revision')!=source.get('revision') or canvas(document.get('text',''))!=source.get('graph'):raise ValueError('VAULT_IMPORT_CANVAS_CHANGED')
            identity=document.get('file_identity')
            if shared_identity is not None and identity!=shared_identity:raise ValueError('VAULT_IMPORT_CANVAS_CHANGED')
            shared_identity=identity
    return body

def command(entries,operation,payload):
    if not isinstance(payload,dict) or len(json.dumps(payload,ensure_ascii=False).encode())>512*1024:raise ValueError('VAULT_REQUEST_INVALID')
    if operation in {'lint','lint-history','lint-review','lint-open'}:
        from backend import data_vault_lint
        return data_vault_lint.command(entries,operation,payload)
    if operation=='read':return result('VAULT_SOURCE',document=read_stable(entries,payload['branch'],payload['path']))
    if operation=='follow':return result('VAULT_LINK',**resolve_link(entries,payload['branch'],payload['path'],payload['link']))
    if operation=='project':
        project=desk.create_project(text(payload.get('title'),120,'VAULT_PROJECT_TITLE_REQUIRED'))
        return result('VAULT_PROJECT_READY',project_id=project['project_id'])
    if operation=='new_task':
        with database() as db:
            if not db.execute('SELECT 1 FROM projects WHERE id=?',(payload.get('project_id'),)).fetchone():raise ValueError('VAULT_PROJECT_REQUIRED')
        return desk.add_task(text(payload.get('title'),180,'VAULT_TASK_TITLE_REQUIRED'),project_id=payload['project_id'])
    if operation=='catalog':
        with database() as db:
            contexts=[dict(id=r['context_id'],head=r['id'],title=r['body']['title'],project_id=r['body']['project_id'],root=r['body']['root']) for r in heads(db).values()]
            projects=[dict(r) for r in db.execute('SELECT id,title,status FROM projects ORDER BY title,id LIMIT 128')]
            tasks=[dict(r) for r in db.execute('SELECT id,title,project_id FROM tasks ORDER BY title,id LIMIT 256')]
        return result('VAULT_CATALOG',contexts=contexts,projects=projects,tasks=tasks)
    with database() as db:
        if operation=='import':
            db.execute('BEGIN IMMEDIATE');body=validate_import(entries,db,payload.get('bundle'));existing=heads(db).get(body['id'])
            if payload.get('expected_head','')!=(existing['id'] if existing else ''):raise ValueError('VAULT_CONTEXT_HEAD_CHANGED')
            return view(entries,append(db,body,existing['id'] if existing else ''))
        if operation=='create':
            db.execute('BEGIN IMMEDIATE');project=payload.get('project_id')
            if not db.execute('SELECT 1 FROM projects WHERE id=?',(project,)).fetchone():raise ValueError('VAULT_PROJECT_REQUIRED')
            branch=payload['branch'];folder=payload.get('folder','')
            if branch in {'site','memory'}:raise ValueError('VAULT_PROJECT_SCOPE_INVALID')
            root=vault._resolve(entries,branch,folder,stat.S_ISDIR);identity=ident(root)
            existing=heads(db)
            for record in existing.values():
                if record['body']['project_id']==project and record['body']['root']['identity']==identity:return view(entries,record)
            if len(existing)>=MAX_CONTEXTS:raise ValueError('VAULT_CONTEXT_LIMIT')
            body=dict(id='vault-project-'+uuid.uuid4().hex,project_id=project,title=text(payload.get('title'),160,'VAULT_TITLE_REQUIRED'),
                root=dict(branch=branch,folder=folder,identity=identity),anchors=[],summaries=[],tasks=[])
            return view(entries,append(db,body))
        record=load(db,payload.get('context_id'));body=json.loads(json.dumps(record['body']))
        if operation=='view':return view(entries,record)
        if operation=='open':
            anchor=next((a for a in body['anchors'] if a['id']==payload.get('anchor_id')),None)
            if anchor is None:raise ValueError('VAULT_ANCHOR_NOT_FOUND')
            return result('VAULT_ANCHOR',anchor=inspect(entries,body,anchor))
        if operation=='export':
            canvases={}
            for a in body['anchors']:
                current=inspect(entries,body,a)
                if current.get('document',{}).get('source','').lower().endswith('.canvas'):
                    document=current['document'];source=(tuple(document['file_identity']),document['revision'])
                    if source not in canvases:canvases[source]=dict(anchor_ids=[],revision=document['revision'],graph=canvas(document['text']))
                    canvases[source]['anchor_ids'].append(a['id'])
            bundle=dict(schema=SCHEMA,body=body,head=record['id'],canvases=list(canvases.values()))
            if len(json.dumps(dict(bundle=bundle,expected_head=record['id']),ensure_ascii=False).encode())>512*1024:raise ValueError('VAULT_EXPORT_ROUNDTRIP_LIMIT')
            return result('VAULT_EXPORT',bundle=bundle,authority='NONE')
        if operation not in {'bind','summary','task','position','repair'}:raise ValueError('VAULT_OPERATION_UNKNOWN')
        db.execute('BEGIN IMMEDIATE');record=load(db,body['id'])
        if payload.get('expected_head')!=record['id']:raise ValueError('VAULT_CONTEXT_HEAD_CHANGED')
        body=json.loads(json.dumps(record['body']));local,key,root=scope(entries,body)
        if operation in {'bind','repair'}:
            document=read_stable(local,key,payload['path']);selected=select(document,payload.get('selector'))
            if document.get('revision')!=payload.get('expected_revision'):raise ValueError('VAULT_SOURCE_REVISION_CHANGED')
            role=payload.get('role','SOURCE')
            if role not in ROLES:raise ValueError('VAULT_ROLE_INVALID')
            previous=next((a for a in body['anchors'] if a['file_identity']==document['file_identity'] and a['selector']==dict(kind=selected['kind'],target=selected['target'])),None)
            if operation=='repair':
                if payload.get('confirmed') is not True:raise ValueError('VAULT_REPAIR_CONFIRMATION_REQUIRED')
                previous=next((a for a in body['anchors'] if a['id']==payload.get('anchor_id')),None)
                if previous is None:raise ValueError('VAULT_ANCHOR_NOT_FOUND')
                if any(a['id']!=previous['id'] and a['file_identity']==document['file_identity'] and a['selector']==dict(kind=selected['kind'],target=selected['target']) for a in body['anchors']):raise ValueError('VAULT_REPAIR_TARGET_EXISTS')
            if previous is None and len(body['anchors'])>=MAX_ANCHORS:raise ValueError('VAULT_ANCHOR_LIMIT')
            anchor=dict(id=previous['id'] if previous else 'vault-node-'+uuid.uuid4().hex,path=payload['path'],file_identity=document['file_identity'],
                selector=dict(kind=selected['kind'],target=selected['target']),alias=text(payload.get('alias',selected.get('label') or Path(payload['path']).name),240,'VAULT_ALIAS_INVALID'),
                role=role,source_revision=document['revision'],identity_basis='EXPLICIT_REPAIR' if operation=='repair' else 'NATIVE_FILE_ID')
            body['anchors']=[a for a in body['anchors'] if a['id']!=anchor['id']]+[anchor]
        elif operation=='summary':
            refs=payload.get('sources')
            if not isinstance(refs,list) or not 1<=len(refs)<=16 or len(body['summaries'])>=64:raise ValueError('VAULT_SUMMARY_SOURCES_REQUIRED')
            checked=[]
            for ref in refs:
                anchor=next((a for a in body['anchors'] if a['id']==ref.get('anchor_id')),None)
                current=inspect(entries,body,anchor) if anchor else {}
                if current.get('state') not in {'CURRENT','CHANGED'} or ref.get('revision')!=current['document']['revision'] or current['document'].get('kind')=='DIRECTORY':raise ValueError('VAULT_SUMMARY_SOURCE_CHANGED')
                checked.append(dict(anchor_id=anchor['id'],revision=ref['revision']))
            summary=dict(id='vault-summary-'+uuid.uuid4().hex,text=text(payload.get('text'),4000,'VAULT_SUMMARY_REQUIRED'),sources=checked,created=desk._now(),kind='PROCESSED_TEXT')
            body['summaries'].append(summary)
        elif operation=='task':
            task=db.execute('SELECT id,title,project_id FROM tasks WHERE id=?',(payload.get('task_id'),)).fetchone()
            if task is None or task['project_id']!=body['project_id']:raise ValueError('VAULT_TASK_PROJECT_MISMATCH')
            if len(body['tasks'])>=64:raise ValueError('VAULT_TASK_LIMIT')
            task=dict(id=task['id'],title=task['title'],review_point=text(payload.get('review_point'),500,'VAULT_REVIEW_POINT_REQUIRED'),recurrence=text(payload.get('recurrence'),240,'VAULT_RECURRENCE_REQUIRED'),folder=str(root),schedule='DECLARATION_ONLY')
            body['tasks']=[t for t in body['tasks'] if t['id']!=task['id']]+[task]
        else:
            anchor=next((a for a in body['anchors'] if a['id']==payload.get('anchor_id')),None)
            current=inspect(entries,body,anchor) if anchor else {}
            if current.get('state') not in {'CURRENT','CHANGED'} or payload.get('expected_revision')!=current['document']['revision']:raise ValueError('VAULT_POSITION_SOURCE_CHANGED')
            position=payload.get('position');length=len(current['document'].get('text',''))
            if not isinstance(position,dict) or set(position)!={'cursor','scroll'} or type(position['cursor']) is not int or not 0<=position['cursor']<=length or type(position['scroll']) not in {int,float} or not 0<=position['scroll']<=1:raise ValueError('VAULT_POSITION_INVALID')
            anchor['position']=dict(revision=current['document']['revision'],value=position)
        return view(entries,append(db,body,record['id']))
