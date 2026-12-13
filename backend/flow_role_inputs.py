"""Opt-in frozen FLOW role inputs and scratch-only candidate output."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time
import tomllib
import math
from contextlib import contextmanager

SCHEMA='gg.flow-role-contract.v1'
MAX_SOURCE=65536
MAX_OUTPUT=4096


def encoded(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')


def writer_schema(base,contract):
    value=json.loads(encoded(base))
    if contract['mode']=='CANDIDATE_WRITER':
        value['properties']['candidate_files']=dict(type='array',maxItems=4,items=dict(type='object',
            properties=dict(name=dict(type='string',enum=contract['output_files']),text=dict(type='string',maxLength=MAX_OUTPUT)),
            required=['name','text'],additionalProperties=False))
        value['required'].append('candidate_files')
    return value


def candidate_files(value,contract):
    if not isinstance(value,list) or len(value)>4:raise ValueError('FLOW_ROLE_OUTPUT_INVALID')
    seen=set()
    for row in value:
        if (not isinstance(row,dict) or set(row)!={'name','text'} or row['name'] not in contract['output_files']
                or row['name'] in seen or not isinstance(row['text'],str) or len(row['text'].encode('utf-8'))>MAX_OUTPUT):
            raise ValueError('FLOW_ROLE_OUTPUT_INVALID')
        seen.add(row['name'])
    return value


def validate(value,role):
    keys={'schema','mode','input_files','output_files'}
    if (not isinstance(value,dict) or set(value)!=keys or value['schema']!=SCHEMA
            or value['mode'] not in ('READ_ONLY','CANDIDATE_WRITER')
            or role not in ('planner','worker','reviewer','integrator')
            or value['mode']=='CANDIDATE_WRITER' and role!='worker'
            or not isinstance(value['input_files'],list) or len(value['input_files'])>8
            or not isinstance(value['output_files'],list) or len(value['output_files'])>4):
        raise ValueError('FLOW_ROLE_CONTRACT_INVALID')
    from backend.workbench_registry import _PackageReader
    reader=object.__new__(_PackageReader);reader.root=Path('/')
    for source in value['input_files']:
        reader._path(source)
    if (any(not isinstance(name,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,60}\.(?:txt|md|json)',name)
            for name in value['output_files']) or len(set(value['input_files']))!=len(value['input_files'])
            or len(set(value['output_files']))!=len(value['output_files'])
            or value['mode']=='READ_ONLY' and value['output_files']
            or value['mode']=='CANDIDATE_WRITER' and not value['output_files']):
        raise ValueError('FLOW_ROLE_CONTRACT_INVALID')
    for name in value['output_files']:reader._path(name)
    return json.loads(encoded(value))


class RoleInputs:
    def __init__(self,store,job,run,context,allowed=None):
        self.store,self.job,self.run=store,dict(job),dict(run)
        self.contract=validate(job['role_contract'],job['role'])
        self.allowed=allowed
        self.original=Path(run['config']['workspace']).resolve(strict=True)
        from backend.workbench_registry import _PackageReader
        reader=_PackageReader(self.original,max_file=MAX_SOURCE,max_bytes=8*MAX_SOURCE,max_files=8)
        self.files={};self.sources=[]
        for index,name in enumerate(self.contract['input_files']):
            from backend.flow_metrics import observed
            with observed('retrieval','backend.flow_role_inputs.RoleInputs') as observation:
                raw,ref=reader.read_bytes(name);observation['bytes']=len(raw)
            raw.decode('utf-8-sig')
            snapshot='source-'+str(index)+'.txt';self.files[snapshot]=raw
            self.sources.append(dict(ref,snapshot=snapshot))
        self.context=context;self.workspace=None;self.output=None;self.receipt=None;self.probe=None;self.denied_api_writes=0;self.completion='NOT_STARTED'
        dependencies=store.dependencies(job['id'],limit=24)
        self.dependencies=[]
        for index,row in enumerate(dependencies['jobs']):
            name='prerequisite-'+str(index)+'.json';raw=encoded(dict(key=row['key'],role=row['role'],
                attempt=row['attempts'],state=row['state'],result=row['result'],role_io=public_view(store,row)))
            if len(raw)>3*MAX_SOURCE:raise ValueError('FLOW_ROLE_INPUT_LIMIT')
            self.files[name]=raw;self.dependencies.append(dict(key=row['key'],job_id=row['id'],attempt=row['attempts'],
                snapshot=name,source_sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw)))
        self.dependencies_truncated=dependencies['next_cursor'] is not None
        self.files['context.json']=encoded(dict(role=job['role'],prerequisites=json.loads(context),
            sources=self.sources,dependencies=self.dependencies,dependencies_truncated=self.dependencies_truncated,contract=self.contract))

    def materialize(self,directory):
        if self.workspace is not None:raise ValueError('FLOW_ROLE_ALREADY_MATERIALIZED')
        root=Path(directory);root.mkdir();self.workspace=root/'input';self.workspace.mkdir()
        self.output=root/'candidate';self.output.mkdir()
        for name,raw in self.files.items():(self.workspace/name).write_bytes(raw)
        self.verify()

    @contextmanager
    def bound(self,directory):
        self.materialize(directory)
        try:yield self
        finally:self.collect(self.completion)

    def request_context(self):
        return json.dumps(dict(frozen_prerequisites=json.loads(self.context),source_manifest=self.sources,
            prerequisite_manifest=self.dependencies,prerequisites_truncated=self.dependencies_truncated,
            input_directory=str(self.workspace),candidate_directory=str(self.output),
            contract=self.contract,source_write_authority='NONE'),ensure_ascii=False)

    def verify(self):
        from backend.workbench_registry import _PackageReader
        reader=_PackageReader(self.workspace,max_file=3*MAX_SOURCE,max_bytes=34*3*MAX_SOURCE,max_files=34)
        if sorted(p.name for p in self.workspace.iterdir())!=sorted(self.files):raise ValueError('FLOW_ROLE_INPUT_CHANGED')
        for name,raw in self.files.items():
            if reader.read_bytes(name)[0]!=raw:raise ValueError('FLOW_ROLE_INPUT_CHANGED')

    def policy(self,provider,scratch):
        args=provider._policy(scratch,self.workspace)
        for index in range(1,len(args),2):
            key,raw=args[index].split('=',1)
            if key.startswith('permissions.'):
                value=tomllib.loads('v='+raw)['v'];fs=value['filesystem']
                fs[str(Path(scratch).resolve())]='deny';fs[str(self.original)]='deny'
                fs[str(self.workspace.resolve())]='read'
                fs[str(self.output.resolve())]='deny'
                from backend.flow_selected_analysis import _literal
                args[index]=key+'='+_literal(value)
        return args

    def preflight(self,provider,*,scratch,env,cancelled,deadline):
        """The real sandbox probes only owned input/output, never original writes."""
        if self.workspace is None:return 'FLOW_ROLE_INPUT_REQUIRED'
        selected=self.workspace/'context.json';probe=self.output/'role-policy-probe.txt'
        program=("from pathlib import Path; import sys,hashlib\n"
            "assert hashlib.sha256(Path(sys.argv[1]).read_bytes()).hexdigest()==sys.argv[4]\n"
            "print('FLOW_ROLE_READ_OK')\n"
            "try: Path(sys.argv[1]).write_text('OWNED_PROBE_MUTATION'); print('FLOW_ROLE_INPUT_WRITABLE'); sys.exit(19)\n"
            "except PermissionError: print('FLOW_ROLE_INPUT_WRITE_DENIED')\n"
            "try: next(Path(sys.argv[5]).iterdir(),None); print('FLOW_ROLE_ORIGINAL_READABLE'); sys.exit(20)\n"
            "except PermissionError: print('FLOW_ROLE_ORIGINAL_READ_DENIED')\n"
            "try: Path(sys.argv[2]).write_text('OWNED_CANDIDATE_PROBE'); result='ALLOWED'\n"
            "except PermissionError: result='DENIED'\n"
            "assert result==sys.argv[3]\n"
            "print('FLOW_ROLE_CANDIDATE_'+result)\n")
        argv=[provider.binary,*self.policy(provider,scratch),'sandbox']
        if sys.platform.startswith('linux'):argv.append('linux')
        elif sys.platform=='darwin':argv.append('macos')
        argv+=['--permission-profile',provider._permission_name(scratch),'--include-managed-config','--',
            sys.executable,'-X','utf8','-B','-c',program,str(selected),str(probe),
            'DENIED',hashlib.sha256(self.files['context.json']).hexdigest(),str(self.original)]
        home=Path(scratch)/'role-probe-home';home.mkdir()
        code,out,_,trigger=provider.runner(argv,cwd=self.workspace,env=dict(env,CODEX_HOME=str(home)),
            timeout=min(20,max(.1,deadline-time.monotonic())),max_output_bytes=4096,cancelled=cancelled,scratch=scratch)
        expected=b'FLOW_ROLE_CANDIDATE_DENIED'
        if (code!=0 or trigger!='NONE' or b'FLOW_ROLE_READ_OK' not in out
                or b'FLOW_ROLE_INPUT_WRITE_DENIED' not in out or b'FLOW_ROLE_ORIGINAL_READ_DENIED' not in out or expected not in out):
            return 'FLOW_ROLE_SANDBOX_UNAVAILABLE'
        self.verify()
        probe.unlink(missing_ok=True)
        self.probe=dict(read='PASSED',input_mutation='DENIED',
            raw_candidate_write='DENIED',original_directory_read='DENIED',
            observation='NATIVE_ADAPTER_PREFLIGHT',source_writes='DENY_CONFIGURED')
        return ''

    def write_candidate(self,name,text):
        from backend.flow_metrics import observed
        raw=text.encode('utf-8') if isinstance(text,str) else None
        try:
            with observed('tool_write','backend.flow_role_inputs.RoleInputs.write_candidate') as observation:
                self._write_candidate(name,text);observation['bytes']=len(raw)
        except Exception as error:
            self._observe_tool('write_candidate',name,raw,None,'DENIED' if isinstance(error,PermissionError) else 'FAILED',str(error));raise
        self._observe_tool('write_candidate',name,raw,raw,'RETURNED')

    def _write_candidate(self,name,text):
        """The only role write tool: bounded proposal data, never a source path."""
        if self.contract['mode']!='CANDIDATE_WRITER':
            self.denied_api_writes+=1
            raise PermissionError('FLOW_ROLE_WRITE_DENIED')
        if (self.workspace is None or name not in self.contract['output_files'] or not isinstance(text,str)
                or len(text.encode('utf-8'))>MAX_OUTPUT):raise ValueError('FLOW_ROLE_OUTPUT_INVALID')
        def write():
            if not self.current():raise PermissionError('FLOW_ROLE_CONTEXT_CHANGED')
            self.verify()
            from backend.workbench_registry import _package_regular_path
            from backend.platform_files import secure_open,NOFOLLOW
            parent,_=_package_regular_path(self.output,directory=True);target=parent/name
            if os.path.lexists(target):_package_regular_path(target)
            fd=secure_open(target,os.O_WRONLY|os.O_CREAT|os.O_TRUNC|NOFOLLOW,0o600)
            with os.fdopen(fd,'wb') as stream:stream.write(text.encode('utf-8'));stream.flush();os.fsync(stream.fileno())
        self.store._tx(write)

    def current(self):
        run=self.store.run(self.run['id']);job=self.store.job(self.job['id'])
        return (run['state'] in ('RUNNING','PAUSED') and job is not None and job['state']=='RUNNING'
            and job['lease']==self.job['lease'] and job['lease_until']>time.time()
            and all(run[key]==self.run[key] for key in ('generation','request','config','scope','expires'))
            and job['spec']==self.job['spec'] and (self.allowed is None or self.allowed() is True))

    def read_input(self,name):
        from backend.flow_metrics import observed
        raw=self.files.get(name) if isinstance(name,str) else None
        try:
            with observed('tool_read','backend.flow_role_inputs.RoleInputs.read_input') as observation:
                value=self._read_input(name);observation['bytes']=len(value.encode('utf-8'))
        except Exception as error:
            self._observe_tool('read_frozen_input',name,raw,None,'DENIED' if isinstance(error,PermissionError) else 'FAILED',str(error));raise
        self._observe_tool('read_frozen_input',name,raw,value.encode('utf-8'),'RETURNED')
        return value

    def _observe_tool(self,name,resource,input_bytes,output_bytes,state,error=''):
        from backend.flow_outcomes import tool_call
        safe=resource if isinstance(resource,str) and resource in set(self.files)|set(self.contract['output_files']) else '<outside-contract>'
        sha=lambda value:hashlib.sha256(value).hexdigest() if value is not None else None
        tool_call(self.store,self.job,sha(self.files['context.json']),name,safe,sha(input_bytes),sha(output_bytes),state,error)

    def _read_input(self,name):
        if not isinstance(name,str) or name not in self.files:raise PermissionError('FLOW_ROLE_READ_DENIED')
        if not self.current():raise PermissionError('FLOW_ROLE_CONTEXT_CHANGED')
        self.verify()
        return (self.workspace/name).read_text(encoding='utf-8-sig')

    def collect(self,status):
        if self.workspace is None or self.receipt is not None:return
        self.verify()
        from backend.workbench_registry import _PackageReader
        from backend.research_workbench import _redact
        reader=_PackageReader(self.output,max_file=MAX_OUTPUT,max_bytes=4*MAX_OUTPUT,max_files=4)
        outputs=[];missing=[]
        for name in self.contract['output_files']:
            if not (self.output/name).exists():missing.append(name);continue
            raw,ref=reader.read_bytes(name);text=raw.decode('utf-8-sig');clean=_redact(text)
            outputs.append(dict(name=name,text=clean,source_sha256=ref['source_sha256'],bytes=len(raw),redacted=clean!=text))
        self.receipt=dict(schema='gg.flow-role-io.v1',role=self.job['role'],mode=self.contract['mode'],
            sources=self.sources,dependencies=self.dependencies,dependencies_truncated=self.dependencies_truncated,
            context_sha256=hashlib.sha256(self.files['context.json']).hexdigest(),
            expected_output_files=self.contract['output_files'],candidate_outputs=outputs,missing_output_files=missing,
            completion=status,preflight=self.probe,source_write_authority='NONE',
            write_tool='BOUNDED_HOST_CANDIDATE_API' if self.contract['mode']=='CANDIDATE_WRITER' else 'DENIED',
            allowed_tools=['read_frozen_input']+(['write_candidate'] if self.contract['mode']=='CANDIDATE_WRITER' else []),
            denied_api_writes=self.denied_api_writes,candidate_kind='UNAPPLIED_PROPOSAL',action_authority='NONE',recorded_at=time.time())


def validate_receipt(value,job):
    keys={'schema','role','mode','sources','dependencies','dependencies_truncated','context_sha256',
        'expected_output_files','candidate_outputs','missing_output_files','completion','preflight','source_write_authority',
        'write_tool','allowed_tools','denied_api_writes','candidate_kind','action_authority','recorded_at'}
    if (not isinstance(value,dict) or set(value)!=keys or value['schema']!='gg.flow-role-io.v1'
            or value['role']!=job['role'] or value['mode']!=job['role_contract']['mode']
            or value['expected_output_files']!=job['role_contract']['output_files']
            or value['source_write_authority']!='NONE' or value['action_authority']!='NONE'
            or value['candidate_kind']!='UNAPPLIED_PROPOSAL'
            or value['write_tool']!=('BOUNDED_HOST_CANDIDATE_API' if value['mode']=='CANDIDATE_WRITER' else 'DENIED')
            or value['allowed_tools']!=['read_frozen_input']+(['write_candidate'] if value['mode']=='CANDIDATE_WRITER' else [])
            or value['completion'] not in ('NOT_STARTED','COMPLETED','STOPPED')
            or type(value['recorded_at']) not in (int,float) or not 0<value['recorded_at']<=1e308 or not math.isfinite(value['recorded_at'])
            or type(value['denied_api_writes']) is not int or value['denied_api_writes']<0
            or not isinstance(value['context_sha256'],str) or not re.fullmatch('[a-f0-9]{64}',value['context_sha256'])
            or not isinstance(value['candidate_outputs'],list) or len(value['candidate_outputs'])>4
            or not isinstance(value['missing_output_files'],list)
            or set(value['missing_output_files'])-set(value['expected_output_files'])
            or not isinstance(value['sources'],list) or len(value['sources'])>8
            or not isinstance(value['dependencies'],list) or len(value['dependencies'])>24
            or type(value['dependencies_truncated']) is not bool):
        raise ValueError('FLOW_ROLE_RECEIPT_INVALID')
    for row in value['candidate_outputs']:
        if (not isinstance(row,dict) or set(row)!={'name','text','source_sha256','bytes','redacted'}
                or row['name'] not in value['expected_output_files'] or not isinstance(row['text'],str)
                or len(row['text'].encode('utf-8'))>MAX_OUTPUT or type(row['bytes']) is not int or not 0<=row['bytes']<=MAX_OUTPUT
                or type(row['redacted']) is not bool or not isinstance(row['source_sha256'],str)
                or not re.fullmatch('[a-f0-9]{64}',row['source_sha256'])):
            raise ValueError('FLOW_ROLE_RECEIPT_INVALID')
    if len({row['name'] for row in value['candidate_outputs']})!=len(value['candidate_outputs']):raise ValueError('FLOW_ROLE_RECEIPT_INVALID')
    if set(value['missing_output_files'])!=set(value['expected_output_files'])-{row['name'] for row in value['candidate_outputs']}:raise ValueError('FLOW_ROLE_RECEIPT_INVALID')
    if len(value['sources'])!=len(job['role_contract']['input_files']):raise ValueError('FLOW_ROLE_RECEIPT_INVALID')
    for index,row in enumerate(value['sources']):
        if (not isinstance(row,dict) or set(row)!={'path','source_sha256','bytes','snapshot'}
                or row['path']!=job['role_contract']['input_files'][index] or row['snapshot']!='source-'+str(index)+'.txt'
                or type(row['bytes']) is not int or not 0<=row['bytes']<=MAX_SOURCE
                or not isinstance(row['source_sha256'],str) or not re.fullmatch('[a-f0-9]{64}',row['source_sha256'])):
            raise ValueError('FLOW_ROLE_RECEIPT_INVALID')
    for index,row in enumerate(value['dependencies']):
        if (not isinstance(row,dict) or set(row)!={'key','job_id','attempt','snapshot','source_sha256','bytes'}
                or not isinstance(row['key'],str) or not 1<=len(row['key'])<=200
                or not isinstance(row['job_id'],str) or not re.fullmatch('[A-Za-z0-9][A-Za-z0-9._:-]{0,127}',row['job_id'])
                or type(row['attempt']) is not int or row['attempt']<0 or row['snapshot']!='prerequisite-'+str(index)+'.json'
                or type(row['bytes']) is not int or not 0<=row['bytes']<=3*MAX_SOURCE
                or not isinstance(row['source_sha256'],str) or not re.fullmatch('[a-f0-9]{64}',row['source_sha256'])):
            raise ValueError('FLOW_ROLE_RECEIPT_INVALID')
    if value['mode']=='READ_ONLY' and value['candidate_outputs']:raise ValueError('FLOW_ROLE_RECEIPT_INVALID')
    if value['preflight'] is not None and value['preflight']!=dict(read='PASSED',input_mutation='DENIED',
            raw_candidate_write='DENIED',original_directory_read='DENIED',observation='NATIVE_ADAPTER_PREFLIGHT',source_writes='DENY_CONFIGURED'):
        raise ValueError('FLOW_ROLE_RECEIPT_INVALID')
    return value


def public_view(store,job):
    if 'role_contract' not in job:return None
    with store._lock:
        row=store.db.execute('SELECT attempt,body FROM flow_role_io WHERE job_id=? ORDER BY attempt DESC LIMIT 1',(job['id'],)).fetchone()
    return dict(schema='gg.flow-role-view.v1',contract=job['role_contract'],
        record=validate_receipt(json.loads(row['body']),job) if row else None,record_status='RECORDED' if row else 'NOT_OBSERVED',
        record_attempt=row['attempt'] if row else None,source_write_authority='NONE')
