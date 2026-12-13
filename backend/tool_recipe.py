"""One fixed local job-review recipe; never starts jobs, models or a runtime.

filter reads an explicit JSON row table. observe waits for an existing FLOW
run and reads its job pages. Both retain typed diagnostic fields and count
everything excluded before returning a bounded result to the current caller.
"""
from __future__ import annotations
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import stat
import sys
import time

SCHEMA = 'gg.tool-recipe.job-review.v1'
INPUT_SCHEMA = 'gg.tool-recipe.job-table.v1'
RULE = 'failed-jobs.1'
MAX_INPUT = 8 * 1024 * 1024
MAX_ROWS = 50000
MAX_OUTPUT = 65536
MAX_PAGES = 16
MAX_CALLS = 128
STATES = frozenset({'READY','WAITING','RUNNING','COMPLETED','FAILED','BLOCKED','CANCELLED'})
SELECTED = frozenset({'FAILED','BLOCKED','CANCELLED'})
FIELDS = ('id','seq','key','state','stage','attempts','duration_ms','cost','ok','tags')


def encoded(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(',',':')).encode('utf-8')


def number(value, lower, upper):
    if type(value) not in (int,float) or not math.isfinite(value) or not lower <= value <= upper:
        raise ValueError('RECIPE_BUDGET_INVALID')
    return float(value)


def local_path(value):
    from backend.platform_files import is_link
    if not isinstance(value, (str,os.PathLike)) or str(value).startswith(('\\\\','//')):
        raise ValueError('RECIPE_LOCAL_FILE_REQUIRED')
    expanded=Path(value).expanduser()
    if str(expanded).startswith(('\\\\','//')):
        raise ValueError('RECIPE_LOCAL_FILE_REQUIRED')
    # Lexical normalization only: resolving an alias could contact its target
    # before the existing no-follow/reparse check has a chance to reject it.
    path=Path(os.path.abspath(expanded))
    for component in reversed((path,*path.parents)):
        if is_link(component):
            raise ValueError('RECIPE_LOCAL_LINK_NOT_ALLOWED')
    return path


def read_table(path):
    from backend.platform_files import secure_open, NOFOLLOW, NONBLOCK
    def unique(pairs):
        result = {}
        for key,value in pairs:
            if key in result: raise ValueError('RECIPE_DUPLICATE_FIELD')
            result[key] = value
        return result
    def constant(_): raise ValueError('RECIPE_NUMBER_INVALID')
    with os.fdopen(secure_open(local_path(path), os.O_RDONLY | NOFOLLOW | NONBLOCK), 'rb') as stream:
        meta = os.fstat(stream.fileno())
        if not stat.S_ISREG(meta.st_mode) or meta.st_size > MAX_INPUT:
            raise ValueError('RECIPE_INPUT_LIMIT')
        data = stream.read(MAX_INPUT+1)
        after = os.fstat(stream.fileno())
        if len(data)>MAX_INPUT: raise ValueError('RECIPE_INPUT_LIMIT')
        if (meta.st_size,meta.st_mtime_ns,meta.st_ctime_ns)!=(after.st_size,after.st_mtime_ns,after.st_ctime_ns):
            raise ValueError('RECIPE_INPUT_CHANGED')
    value = json.loads(data.decode('utf-8-sig'),object_pairs_hook=unique,parse_constant=constant)
    if type(value) is not dict or set(value)!={'schema','rows'} or value['schema']!=INPUT_SCHEMA:
        raise ValueError('RECIPE_INPUT_SCHEMA')
    if type(value['rows']) is not list or len(value['rows'])>MAX_ROWS:
        raise ValueError('RECIPE_ROW_LIMIT')
    return value['rows'],len(data),hashlib.sha256(data).hexdigest()


def project(row):
    if type(row) is not dict or type(row.get('state')) is not str or row.get('state') not in STATES: return None
    result = {}
    for key in FIELDS:
        value = row.get(key)
        if value is not None:
            if key in ('id','key','state','stage'):
                if type(value) is not str or len(value)>160 or any(ord(c)<32 for c in value): return None
            elif key in ('seq','attempts'):
                if type(value) is not int or not 0<=value<2**53: return None
            elif key in ('duration_ms','cost'):
                if type(value) not in (int,float) or not math.isfinite(value) or not 0<=value<2**53: return None
            elif key=='ok':
                if type(value) is not bool: return None
            elif key=='tags':
                if type(value) is not list or len(value)>16 or any(type(v) is not str or len(v)>80 or any(ord(c)<32 for c in v) for v in value): return None
        result[key]=value
    return result


def definitions(*, recovered=False):
    """Select only FLOW observation declarations from the existing passive reader."""
    from backend.application_paths import PROJECT_ROOT
    from backend import workbench_registry as registry, flow_operator as flow
    catalog=registry._tool_catalog(repo_root=PROJECT_ROOT,selected='flow')
    rows={row['operation']:row for row in catalog['operations']}
    wanted=('recover',) if recovered else ('wait','status','jobs')
    if any(name not in rows for name in wanted): raise ValueError('RECIPE_DEFINITION_UNAVAILABLE')
    digest=hashlib.sha256(Path(flow.__file__).read_bytes()).hexdigest()
    contracts={
        'wait': {'run_id':'string: exact existing public run','timeout_s':'finite number: 0<seconds<=60'},
        'status': {'run_id':'string: exact existing public run'},
        'jobs': {'run_id':'string: exact existing public run','after':'integer>=0','limit':'integer1..200','state':'empty string'},
        'recover': {'run_id':'string: exact existing natively selected public run',
                    'view':'snapshot or jobs','after':'integer>=0','limit':'integer1..200'},
    }
    answer=[]
    for name in wanted:
        row=rows[name]
        if row['reference']['source_sha256']!=digest: raise ValueError('RECIPE_DEFINITION_CHANGED')
        answer.append({'adapter':'flow','operation':name,'reference':row['reference'],
            'recipe_typed_input':contracts[name],'native_output':'JSON object; validated before projection',
            'action_authority':'NONE','capability_is_not_authorization':True})
    return answer,digest


class Recipe:
    def __init__(self,timeout=10,max_output=16384,cancel_file=None):
        self.started=time.monotonic()
        self.timeout=number(timeout,.01,60)
        if type(max_output) is not int or not 8192<=max_output<=MAX_OUTPUT:
            raise ValueError('RECIPE_OUTPUT_BUDGET_INVALID')
        self.cap=max_output
        self.cancel=local_path(cancel_file) if cancel_file is not None else None
        self.result={'schema':SCHEMA,'recipe':'job-review','rule_version':RULE,'state':'DONE','reason':'',
            'recipe_revision':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'selected_states':sorted(SELECTED),'projection':list(FIELDS),'records':[],
            'inspected_rows':0,'selected_rows':0,'included_rows':0,
            'excluded':{'state_not_selected':0,'invalid_record':0,'output_limit':0},
            'unprojected_fields':0,'unread_rows':0,'source_complete':True,'steps':[],
            'tool_definitions':[],'recipe_api_calls':0,'expired_status_slices':0,'pages':0,
            'authority':{'action_authority':'NONE','new_grant_created':False,'worker_cancel_requested':False},
            'limits':{'input_bytes':MAX_INPUT,'rows':MAX_ROWS,'output_bytes':max_output,
                      'timeout_seconds':self.timeout,'pages':MAX_PAGES,'recipe_api_calls':MAX_CALLS}}
        self.record_bytes=0

    def checkpoint(self):
        if self.cancel is not None and local_path(self.cancel).exists():
            raise InterruptedError('RECIPE_OBSERVATION_CANCELLED')
        if time.monotonic()-self.started>=self.timeout: raise TimeoutError('RECIPE_TIMEOUT')

    def rows(self,rows):
        if self.result['inspected_rows']+len(rows)>MAX_ROWS: raise ValueError('RECIPE_ROW_LIMIT')
        for row in rows:
            self.checkpoint()
            self.result['inspected_rows']+=1
            value=project(row)
            if value is None:
                self.result['excluded']['invalid_record']+=1
            elif value['state'] not in SELECTED:
                self.result['excluded']['state_not_selected']+=1
            else:
                self.result['selected_rows']+=1
                self.result['unprojected_fields']+=len(set(row)-set(FIELDS))
                cost=len(encoded(value))+1
                if self.record_bytes+cost>self.cap-4096:
                    self.result['excluded']['output_limit']+=1
                else:
                    self.result['records'].append(value)
                    self.record_bytes+=cost
                    self.result['included_rows']+=1

    def finish(self):
        if self.result['state']=='DONE' and self.result['excluded']['output_limit']:
            self.result.update(state='PARTIAL',reason='RECIPE_OUTPUT_LIMIT')
        self.result['duration_ms']=round((time.monotonic()-self.started)*1000,3)
        self.result['observed_at']=datetime.now(timezone.utc).isoformat()
        self.result['output_bytes']=0
        for _ in range(3): self.result['output_bytes']=len(encoded(self.result))
        if self.result['output_bytes']>self.cap:
            # Never silently return an envelope beyond its advertised bound.
            raise ValueError('RECIPE_ENVELOPE_LIMIT')
        return self.result


def execute(mode,*,path=None,run_id=None,timeout=10,max_output=16384,cancel_file=None,recovered=False):
    recipe=None
    try:
        if mode not in ('filter','observe'): raise ValueError('RECIPE_MODE_INVALID')
        if type(recovered) is not bool or recovered and mode!='observe':
            raise ValueError('RECIPE_RECOVERY_OBSERVE_ONLY')
        recipe=Recipe(timeout,max_output,cancel_file)
        recipe.checkpoint()
        result=recipe.result
        if mode=='filter':
            rows,size,revision=read_table(path)
            result.update(input_bytes=size,input_revision=revision,unread_rows=len(rows))
            result['steps'].append({'step':'read-local-table','rows':len(rows),'bytes':size,'revision':revision})
            try: recipe.rows(rows)
            finally: result['unread_rows']=len(rows)-result['inspected_rows']
            result['steps'].append({'step':'project-failed-jobs','inspected':result['inspected_rows'],
                'selected':result['selected_rows'],'included':result['included_rows'],'excluded':dict(result['excluded'])})
        else:
            from backend import flow_operator as flow
            flow._payload('jobs',{'run_id':run_id,'after':0,'limit':200,'state':''})
            selected,definition_revision=definitions(recovered=recovered)
            result['tool_definitions']=selected
            endpoint=(os.environ.get('GG_FLOW_ENDPOINT'),os.environ.get('GG_FLOW_CLIENT'))
            result.update(source_complete=False,unread_rows=None,run_id=run_id)
            if recovered:
                result['observation_route']='NATIVE_SELECTED_READ_ONLY_RECOVERY'
            def guard():
                recipe.checkpoint()
                if endpoint!=(os.environ.get('GG_FLOW_ENDPOINT'),os.environ.get('GG_FLOW_CLIENT')):
                    raise ValueError('RECIPE_TARGET_CHANGED')
                if hashlib.sha256(Path(flow.__file__).read_bytes()).hexdigest()!=definition_revision:
                    raise ValueError('RECIPE_DEFINITION_CHANGED')
                if result['recipe_api_calls']>=MAX_CALLS: raise ValueError('RECIPE_CALL_LIMIT')
            def valid(reply):
                if type(reply) is not dict: raise ValueError('RECIPE_NATIVE_RESULT_INVALID')
                if reply.get('reason')=='FLOW_CLIENT_INTERRUPTED':
                    raise InterruptedError('RECIPE_OBSERVATION_CANCELLED')
                if reply.get('status')=='ERROR':
                    raise ValueError('RECIPE_FLOW_'+str(reply.get('reason','ERROR'))[:80])
                target=reply.get('run') or reply.get('task')
                if target is not None and (type(target) is not dict or target.get('id')!=run_id):
                    raise ValueError('RECIPE_TARGET_CHANGED')
            def read_recovered(view, payload, remaining):
                # The existing native selection/turn/source fence remains the
                # only authority for this read. Never adopt operator ownership
                # or silently retry through the normal control-bound route.
                reply=flow.command('recover',dict(payload,view=view),timeout_s=min(.25,remaining))
                if type(reply) is dict and reply.get('status')=='ERROR':
                    return reply  # Existing slice expiry/interruption/error rules remain unchanged.
                valid(reply)
                if (reply.get('schema')!='gg.flow-read-recovery.v1' or reply.get('read_only') is not True
                        or reply.get('execution_authority')!='NONE' or reply.get('control_recovered') is not False
                        or reply.get('source_approval')!='NOT_REVALIDATED' or reply.get('view')!=view
                        or type(reply.get('data')) is not dict):
                    raise ValueError('RECIPE_READ_CONTEXT_INVALID')
                value=reply['data']
                valid(value)
                return value
            while True:
                guard()
                result['recipe_api_calls']+=1
                remaining=recipe.timeout-(time.monotonic()-recipe.started)
                if recovered:
                    reply=read_recovered('snapshot',{'run_id':run_id,'after':0,'limit':1},remaining)
                else:
                    reply=flow.wait(run_id,timeout_s=min(.25,remaining))
                recipe.checkpoint()
                # This existing native error describes an expired status-read
                # slice, not a failed/uncertain job creation. The next finite
                # observation still passes total deadline/cancel/target/source
                # fences and the unchanged recipe API call cap in guard().
                if (type(reply) is dict and reply.get('status')=='ERROR'
                        and reply.get('reason')=='FLOW_COMMAND_EXPIRED'):
                    result['expired_status_slices']+=1
                    continue
                valid(reply)
                if reply.get('status')=='WAIT_TIMEOUT':
                    valid(reply.get('observation',{}))
                    continue
                target=reply.get('run') or reply.get('task') or {}
                if recovered and target.get('state') in ('READY','RUNNING'):
                    time.sleep(min(.2,max(0,recipe.timeout-(time.monotonic()-recipe.started))))
                    continue
                if target.get('state') not in ('COMPLETED','FAILED','CANCELLED','PAUSED'):
                    raise ValueError('RECIPE_NATIVE_RESULT_INVALID')
                result['run_state']=target['state']
                result['steps'].append({'step':'observe-existing-run','state':target['state'],
                    'native_permission':'RETURNED' if 'permission' in reply else 'UNKNOWN_NOT_RETURNED'})
                break
            after=0
            for _ in range(MAX_PAGES):
                guard()
                result['recipe_api_calls']+=1
                remaining=recipe.timeout-(time.monotonic()-recipe.started)
                if recovered:
                    page=read_recovered('jobs',{'run_id':run_id,'after':after,'limit':200},remaining)
                else:
                    page=flow.command('jobs',{'run_id':run_id,'after':after,'limit':200,'state':''},
                                      timeout_s=min(.5,remaining))
                recipe.checkpoint()
                valid(page)
                rows=page.get('jobs')
                if type(rows) is not list or len(rows)>200: raise ValueError('RECIPE_NATIVE_RESULT_INVALID')
                previous=after
                for row in rows:
                    # The actual native public job projection omits run_id.
                    # The exact request (and recovered envelope when selected)
                    # binds the page; an explicitly foreign row still fails.
                    if (type(row) is not dict or row.get('run_id',run_id)!=run_id or type(row.get('seq')) is not int
                            or row['seq']<=previous): raise ValueError('RECIPE_TARGET_OR_CURSOR_CHANGED')
                    previous=row['seq']
                cursor=page.get('next_cursor')
                if cursor is not None and (type(cursor) is not int or not rows or cursor!=previous):
                    raise ValueError('RECIPE_CURSOR_INVALID')
                recipe.rows(rows)
                result['pages']+=1
                counts=page.get('counts')
                if type(counts) is not dict or type(counts.get('total')) is not int:
                    raise ValueError('RECIPE_NATIVE_RESULT_INVALID')
                total=counts['total']
                if total<result['inspected_rows']:
                    raise ValueError('RECIPE_NATIVE_RESULT_INVALID')
                result['unread_rows']=total-result['inspected_rows'] if total is not None else None
                result['next_cursor']=cursor
                if cursor is None:
                    if total is not None and total!=result['inspected_rows']:
                        raise ValueError('RECIPE_PAGINATION_INCOMPLETE')
                    result.update(source_complete=True,unread_rows=0)
                    break
                after=cursor
            if not result['source_complete']:
                result.update(state='PARTIAL',reason='RECIPE_PAGE_LIMIT')
            result['steps'].append({'step':'filter-job-pages','inspected':result['inspected_rows'],
                'included':result['included_rows'],'excluded':dict(result['excluded']),
                'source_complete':result['source_complete'],'next_cursor':result.get('next_cursor')})
            if hashlib.sha256(Path(flow.__file__).read_bytes()).hexdigest()!=definition_revision:
                raise ValueError('RECIPE_DEFINITION_CHANGED')
        return recipe.finish()
    except (KeyboardInterrupt,InterruptedError) as error:
        state,reason='CANCELLED','RECIPE_OBSERVATION_CANCELLED'
    except TimeoutError:
        state,reason='TIMEOUT','RECIPE_TIMEOUT'
    except (OSError,ValueError,TypeError,RecursionError,OverflowError) as error:
        state='ERROR'
        reason=str(error) if isinstance(error,ValueError) and str(error).startswith(('RECIPE_','FLOW_')) else 'RECIPE_INPUT_OR_TRANSPORT_INVALID'
    if recipe is not None:
        recipe.result.update(state=state,reason=reason,source_complete=False)
        try: return recipe.finish()
        except ValueError: pass
    return {'schema':SCHEMA,'state':state,'reason':reason,'records':[],
            'authority':{'action_authority':'NONE','new_grant_created':False,'worker_cancel_requested':False}}



def discovery_main(argv):
    """Read-only catalog and public-result views in this existing recipe CLI."""
    from backend import workbench_registry as registry
    parser = argparse.ArgumentParser(description='Bounded current local tool discovery and public result reopening')
    sub = parser.add_subparsers(dest='mode', required=True)
    command = sub.add_parser('catalog')
    command.add_argument('task')
    command.add_argument('--limit', type=int, default=8)
    command.add_argument('--cursor')
    command.add_argument('--details', action='store_true')
    command = sub.add_parser('result')
    command.add_argument('adapter')
    command.add_argument('operation')
    command.add_argument('source')
    command.add_argument('--limit', type=int, default=4096)
    command.add_argument('--cursor')
    command.add_argument('--revision')
    command = sub.add_parser('blender-catalog')
    command.add_argument('--twice', action='store_true', help='Repeat the same passive read to observe in-process metadata reuse')
    command = sub.add_parser('blender-call', help='Call the fixed native Blender MCP with its existing read-only restriction')
    command.add_argument('operation')
    command.add_argument('--arguments', default='{}', help='JSON object; never a shell or executable')
    command.add_argument('--responses', help='Explicit local JSON array of inputResponses, consumed only after a matching input_required result')
    command.add_argument('--timeout', type=float, default=10)
    command = sub.add_parser('catalog-evaluate',help='Evaluate one fixed local task example; no arbitrary runner or model call')
    command.add_argument('task')
    choice=command.add_mutually_exclusive_group()
    choice.add_argument('--input',dest='source',help='Explicit local job table for the existing fixed filter')
    choice.add_argument('--run',dest='run_id',help='Exact existing FLOW run; never a new job')
    command.add_argument('--recovered',action='store_true',help='Explicit native-selected read-only recovery, as in observe')
    command.add_argument('--timeout',type=float,default=10)
    command.add_argument('--encoding',choices=('o200k_base',),help='Explicit offline encoding for raw JSON text; never inferred from current model/provider')
    args = parser.parse_args(argv)
    try:
        if args.mode == 'catalog':
            value = registry.tool_discovery(args.task, limit=args.limit, cursor=args.cursor, detail=args.details)
        elif args.mode == 'result':
            from backend.platform_files import secure_open, NOFOLLOW, NONBLOCK
            with os.fdopen(secure_open(local_path(args.source), os.O_RDONLY | NOFOLLOW | NONBLOCK), 'rb') as stream:
                info = os.fstat(stream.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_size > registry._TOOL_RESULT_BYTES:
                    raise ValueError('TOOL_NATIVE_RESULT_INVALID')
                raw = stream.read(registry._TOOL_RESULT_BYTES + 1)
                after = os.fstat(stream.fileno())
                if (info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns) != (after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns):
                    raise ValueError('TOOL_RESULT_CHANGED')
            if len(raw) > registry._TOOL_RESULT_BYTES:
                raise ValueError('TOOL_NATIVE_RESULT_INVALID')
            def unique(pairs):
                result = {}
                for key, child in pairs:
                    if key in result:
                        raise ValueError('TOOL_NATIVE_RESULT_INVALID')
                    result[key] = child
                return result
            native = json.loads(raw.decode('utf-8-sig'), object_pairs_hook=unique)
            value = registry.tool_result_page(args.adapter, args.operation, native, cursor=args.cursor,
                limit=args.limit, expected_revision=args.revision)
        elif args.mode == 'blender-catalog':
            value = blender_catalog(twice=args.twice)
        elif args.mode == 'blender-call':
            arguments = _mcp_json(args.arguments.encode('utf-8'))
            answers = []
            if args.responses:
                answers = _mcp_response_file(args.responses)
            def show_input(card):
                print(encoded(card).decode('utf-8'),flush=True)
                return answers.pop(0) if answers else None
            value = blender_tool_call(args.operation,arguments,respond=show_input,timeout=args.timeout)
            value['unused_input_responses']=len(answers)
        else:
            value=catalog_evaluate(args.task,path=args.source,run_id=args.run_id,recovered=args.recovered,timeout=args.timeout,encoding=args.encoding)
        print(encoded(value).decode('utf-8'))
        return {'INPUT_REQUIRED':4,'NATIVE_ERROR':2,'PARTIAL':3,'PROPOSED':4,'ERROR':2}.get(value.get('state'),0)
    except (OSError, ValueError, TypeError, RecursionError, OverflowError) as error:
        code = str(error)
        if not code.startswith(('TOOL_', 'RECIPE_')) or len(code) > 100:
            code = 'TOOL_DISCOVERY_UNAVAILABLE'
        value = {'schema': 'gg.workbench.tool-discovery-error.v1', 'state': 'ERROR', 'reason': code,
                 'action_authority': 'NONE'}
        if args.mode in ('blender-call','catalog-evaluate'):
            # A native tools/call may already have reached its server before
            # timeout or a changed source/context stops this client. An error
            # is not proof of no execution and must never suggest replay.
            value.update(native_call_state='UNKNOWN', automatic_replay=False)
        else:
            value['executed'] = False
        print(encoded(value).decode('utf-8'))
        return 2


def _mcp_json(raw):
    if not isinstance(raw,bytes) or len(raw)>65536:
        raise ValueError('TOOL_INPUT_JSON_LIMIT')
    def unique(pairs):
        answer={}
        for key,value in pairs:
            if key in answer:raise ValueError('TOOL_INPUT_JSON_INVALID')
            answer[key]=value
        return answer
    try:
        return json.loads(raw.decode('utf-8-sig'),object_pairs_hook=unique,
            parse_constant=lambda _:(_ for _ in ()).throw(ValueError('TOOL_INPUT_JSON_INVALID')))
    except (UnicodeError,json.JSONDecodeError,RecursionError):
        raise ValueError('TOOL_INPUT_JSON_INVALID') from None


def _mcp_response_file(path):
    """Explicit inert response data; no credential lookup or command loading."""
    from backend.platform_files import secure_open,NOFOLLOW,NONBLOCK
    with os.fdopen(secure_open(local_path(path),os.O_RDONLY|NOFOLLOW|NONBLOCK),'rb') as stream:
        before=os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size>65536:
            raise ValueError('TOOL_INPUT_JSON_LIMIT')
        raw=stream.read(65537);after=os.fstat(stream.fileno())
        if (before.st_ino,before.st_size,before.st_mtime_ns,before.st_ctime_ns)!=(after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns):
            raise ValueError('TOOL_INPUT_SOURCE_CHANGED')
    result=_mcp_json(raw)
    if not isinstance(result,list) or len(result)>7 or any(not isinstance(x,dict) for x in result):
        raise ValueError('TOOL_INPUT_RESPONSES_INVALID')
    return result


def _mcp_task_pointer():
    """Continuity observation only; this neither verifies nor grants authority.

    Keep the already published task selection private. Missing native scope
    remains missing; it is not replaced with a synthetic approval/context.
    """
    from backend.task_scoped_action_grant import _runtime_payload,DEFAULT_MANDATE_ROOT
    value=_runtime_payload(DEFAULT_MANDATE_ROOT)
    return hashlib.sha256(encoded(value)).hexdigest()


@contextmanager
def _blender_recipe_session(*,timeout=10,capabilities=None):
    """One fixed native read-only adapter, no caller-selected program/server."""
    from backend.application_paths import PROJECT_ROOT
    from backend.tool_catalog_transport import StdioToolSession
    script=PROJECT_ROOT/'tools/blender/gg_blender_mcp.py'
    revision=hashlib.sha256(script.read_bytes()).hexdigest()
    command=[sys.executable,'-X','utf8','-B',str(script),'mcp','--read-only']
    with StdioToolSession(command,cwd=PROJECT_ROOT,pins={script:revision},timeout=timeout,capabilities=capabilities) as session:
        yield session,revision


def blender_tool_call(operation,arguments,*,respond=None,timeout=10,max_rounds=4):
    """Public fixed-adapter recipe for one call and explicit input answers.

    ``respond(card)`` may display inputRequests and return a chosen response
    object. It runs synchronously on the caller; after it returns, the same
    finite transport deadline, native selection and source pins are checked
    before another request. The transport closes its owned process at expiry
    even while the caller owns the display/input callback. Returning None leaves INPUT_REQUIRED incomplete
    and closes the session; calling this API again is a new call, never a
    disguised continuation. No response is fabricated or collected implicitly.
    """
    from backend.tool_catalog_transport import ToolInputCall
    from backend import workbench_registry as registry
    if (not isinstance(operation,str) or not re_tool_name(operation) or not isinstance(arguments,dict)
            or (respond is not None and not callable(respond))):
        raise ValueError('TOOL_INPUT_CALL_INVALID')
    # Resolve the selected native declaration before starting its fixed server.
    selected=registry.tool_command_reference('blender',operation)
    if selected['path']!='tools/blender/gg_blender_mcp.py' or operation=='mcp':
        raise ValueError('TOOL_INPUT_OPERATION_UNSUPPORTED')
    task_pointer=_mcp_task_pointer()
    with _blender_recipe_session(timeout=timeout,capabilities={'elicitation':{'form':{}}}) as (session,revision):
        if selected['source_sha256']!=revision:
            raise ValueError('TOOL_CATALOG_SOURCE_CHANGED')
        identity=hashlib.sha256(encoded({'operation':operation,'source':revision,'task':task_pointer})).hexdigest()
        cache=registry.McpToolCatalogCache(session.request,poll_notifications=session.poll_notifications,
                                           subscribe_tools=session.subscribe_tools)
        session.notification_handler=cache.invalidate
        catalog=cache.read(revision)
        if not any(row.get('name')==operation for row in catalog['tools']):
            raise ValueError('TOOL_INPUT_OPERATION_UNAVAILABLE')
        request=session.request
        def guarded(method,params):
            if _mcp_task_pointer()!=task_pointer:
                raise ValueError('TOOL_INPUT_CONTEXT_CHANGED')
            session.poll_notifications()
            return request(method,params)
        call=ToolInputCall(guarded,operation,arguments,identity=identity,max_rounds=max_rounds)
        value=call.start()
        while value['resultType']=='input_required':
            # The opaque requestState stays inside the original call, rather
            # than becoming data that a user must copy, approve or edit.
            card={'schema':'gg.tool-recipe.mcp-call.v1','state':'INPUT_REQUIRED','adapter':'blender',
                'operation':operation,'input_requests':call.pending['inputRequests'],'round':call.rounds,
                'remaining_ms':max(0,int((session.deadline-time.monotonic())*1000)),
                'action_authority':'NONE','native_restriction':'READ_ONLY'}
            responses=None if respond is None else respond(card)
            if _mcp_task_pointer()!=task_pointer:
                raise ValueError('TOOL_INPUT_CONTEXT_CHANGED')
            session.poll_notifications()
            if responses is None:
                return {**card,'continued':False,'native_result_type':'input_required','session_closed':True}
            value=call.continue_with(responses,identity=identity)
        return {'schema':'gg.tool-recipe.mcp-call.v1','state':'NATIVE_ERROR' if value.get('isError') is True else 'RESPONSE_COMPLETE','adapter':'blender','operation':operation,
            'native_result':value,'rounds':call.rounds,'continued':call.rounds>1,
            'action_authority':'NONE','native_restriction':'READ_ONLY','session_closed':True,
            'task_scope_continuity':'UNCHANGED_PRIVATE_POINTER_ONLY','task_authorization':'NOT_EVALUATED',
            'semantic_success':'NOT_INFERRED_FROM_COMPLETE'}


def re_tool_name(value):
    import re
    return re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,127}',value) is not None


def _token_measurement(raw,*,encoding=None):
    """Byte/character measurements never masquerade as model token counts."""
    from importlib.metadata import PackageNotFoundError,version
    installed={}
    for package in ('tiktoken','tokenizers','transformers','sentencepiece'):
        try:installed[package]={'status':'DISTRIBUTION_METADATA_FOUND_NOT_LOADED','declared_version':version(package),'loaded_version':'UNKNOWN'}
        except PackageNotFoundError:installed[package]={'status':'NOT_INSTALLED','declared_version':None,'loaded_version':'UNKNOWN'}
        except (OSError,ValueError):installed[package]={'status':'METADATA_UNAVAILABLE','declared_version':None,'loaded_version':'UNKNOWN'}
    from backend.tool_catalog_tokenizer import count_json_text
    return {'utf8_bytes':len(raw),'unicode_codepoints':len(raw.decode('utf-8')),
        'json_serialization':'UTF8_JSON_ENSURE_ASCII_FALSE_COMPACT_INSERTION_ORDER',
        'encoding_tokens':count_json_text(raw,encoding=encoding),
        'model_tokens':{'status':'UNKNOWN_CURRENT_MODEL_OR_PROVIDER_USAGE' if encoding else 'UNKNOWN_NO_CONFIGURED_OFFLINE_TOKENIZER','count':None,
            'model':None,'encoding':None,'installed_packages':installed,
            'dependency_plan':['Select the exact target model and tokenizer encoding.',
                'Make its independently verified tokenizer package and vocabulary available locally; no download or installation is performed here.',
                'Bind the offline tokenizer version/vocabulary revision and count these same frozen metadata/result bytes before accepting the token criterion.']}}


def catalog_evaluate(task,*,path=None,run_id=None,recovered=False,timeout=10,encoding=None):
    """Bind a real fixed example to its selected tool and documentation.

    Only the existing local job-table filter, existing-run FLOW observation
    and native Blender read-only refusal are available. Missing examples and
    missing exact model-token measurements remain explicit incomplete work.
    This is not a callback/shell/adapter runner selected by the input table.
    """
    from backend import workbench_registry as registry
    from backend.application_paths import PROJECT_ROOT
    if path is not None and run_id is not None:raise ValueError('TOOL_EVALUATION_INPUT_CONFLICT')
    if type(recovered) is not bool:raise ValueError('TOOL_EVALUATION_INPUT_INVALID')
    if encoding not in (None,'o200k_base'):raise ValueError('TOOL_TOKENIZER_ENCODING_UNSUPPORTED')
    number(timeout,.01,30)
    own_revision=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    found=registry.tool_discovery(task,limit=1,detail=True)
    if not found['rows']:
        return {'schema':'gg.tool-recipe.catalog-evaluation.v1','state':'PROPOSED','reason':'TOOL_NOT_FOUND',
                'task':task,'selected':None,'native_call_state':'NOT_ATTEMPTED','action_authority':'NONE'}
    selected=found['rows'][0];pair=(selected['adapter'],selected['operation'])
    mode='MISSING_RUNNABLE_EXAMPLE';result=None;checked=None
    if pair==('flow','jobs') and (path is not None or run_id is not None):
        if path is not None:
            if recovered:raise ValueError('RECIPE_RECOVERY_OBSERVE_ONLY')
            mode='EXPLICIT_TABLE_FILTER_ONLY'
            result=execute('filter',path=path,timeout=timeout)
        else:
            mode='EXISTING_NATIVE_FLOW_OBSERVATION'
            result=execute('observe',run_id=run_id,recovered=recovered,timeout=timeout)
        checked=result.get('state')=='DONE' and result.get('source_complete') is True
    elif pair==('blender','export_glb') and path is None and run_id is None and not recovered:
        mode='NATIVE_READ_ONLY_REFUSAL'
        result=blender_tool_call('export_glb',{},timeout=timeout)
        native=result.get('native_result',{})
        checked=False
        if native.get('isError') is True and native.get('content'):
            try:payload=json.loads(native['content'][0]['text'])
            except (ValueError,TypeError,KeyError):payload={}
            checked=(payload.get('error')=='BLENDER_READ_ONLY_CHANGE_BLOCKED'
                     and payload.get('permission',{}).get('restriction')=='READ_ONLY')
    elif path is not None or run_id is not None or recovered:
        raise ValueError('TOOL_EVALUATION_EXAMPLE_UNSUPPORTED')
    # Preserve the actual outcome if current source/document drift is observed;
    # never report an error as proof that no native read/call happened.
    changed=[]
    refs=[selected['reference']]
    document=selected['documentation'].get('source')
    if document:refs.append(document)
    for ref in refs:
        try:current=hashlib.sha256((PROJECT_ROOT/ref['path']).read_bytes()).hexdigest()
        except OSError:current=None
        if current!=ref['source_sha256']:changed.append(ref['path'])
    if hashlib.sha256(Path(__file__).read_bytes()).hexdigest()!=own_revision:changed.append('backend/tool_recipe.py')
    native_used=mode=='EXISTING_NATIVE_FLOW_OBSERVATION' and checked is True
    case_failed=result is not None and checked is not True
    metrics={'selected_metadata':_token_measurement(encoded(selected),encoding=encoding),
             'returned_result':None if result is None else _token_measurement(encoded(result),encoding=encoding),
             'full_catalog_utf8_bytes':found['catalog_json_bytes'],
             'token_criterion':'NOT_VERIFIED_OFFLINE_TOKENIZER_REQUIRED'}
    tokens_verified=(metrics['selected_metadata']['encoding_tokens']['status']=='VERIFIED_OFFLINE_ENCODING_COUNT'
        and metrics['returned_result'] is not None
        and metrics['returned_result']['encoding_tokens']['status']=='VERIFIED_OFFLINE_ENCODING_COUNT')
    if tokens_verified:metrics['token_criterion']='VERIFIED_RAW_JSON_IN_EXPLICIT_ENCODING_NOT_PROVIDER_USAGE'
    return {'schema':'gg.tool-recipe.catalog-evaluation.v1',
        'state':'ERROR' if changed or case_failed else 'PROPOSED' if result is None else 'EVALUATED' if tokens_verified else 'PARTIAL',
        'reason':'TOOL_EVALUATION_SOURCE_CHANGED' if changed else 'MISSING_RUNNABLE_EXAMPLE' if result is None else 'FIXED_EXAMPLE_DID_NOT_PASS' if case_failed else '' if tokens_verified else 'TOKENIZER_NOT_AVAILABLE_OR_NOT_CONFIGURED',
        'task':task,'selected':selected,'selected_namespace':selected['adapter']+'/'+selected['operation'],
        'example':{'mode':mode,'functional_check_passed':checked,
            'scope':'NATIVE_FLOW_READ_AND_FIXED_FILTER' if native_used else 'LOCAL_TABLE_ONLY_NOT_NATIVE_FLOW' if mode=='EXPLICIT_TABLE_FILTER_ONLY' else 'NATIVE_READ_ONLY_ERROR_ONLY_NOT_EXPORT' if mode=='NATIVE_READ_ONLY_REFUSAL' else 'NOT_RUN',
            'native_operations':[] if result is None else [x['adapter']+'/'+x['operation'] for x in result.get('tool_definitions',[])],
            'result_fields':[] if result is None else sorted(result),'whole_user_goal_verified':False},
        'result':result,'measurements':metrics,'source_changes':changed,
        'recipe_source_revision':own_revision,'native_call_state':'NOT_ATTEMPTED' if result is None else 'OBSERVED_RESULT_RETAINED',
        'action_authority':'NONE','automatic_replay':False,'observed_at':datetime.now(timezone.utc).isoformat()}


def blender_catalog(*, twice=False):
    """Consume only the bundled Blender bridge over actual read-only stdio.

    One finite context owns its existing stateless server for all pages and
    notifications, never Blender or a sidecar. No endpoint, executable path or
    server authority comes from input. The static server does not advertise
    subscriptions; this message transport does not invent that capability.
    """
    from backend import workbench_registry as registry
    from backend.application_paths import PROJECT_ROOT
    from backend.tool_catalog_transport import StdioToolSession
    script = PROJECT_ROOT / 'tools/blender/gg_blender_mcp.py'
    source_revision = hashlib.sha256(script.read_bytes()).hexdigest()
    command = [sys.executable, '-X', 'utf8', '-B', str(script), 'mcp', '--read-only']
    with StdioToolSession(command, cwd=PROJECT_ROOT, pins={script: source_revision}) as session:
        cache = registry.McpToolCatalogCache(session.request, poll_notifications=session.poll_notifications,
                                            subscribe_tools=session.subscribe_tools)
        session.notification_handler = cache.invalidate
        first = cache.read(source_revision)
        reader = registry._PackageReader(PROJECT_ROOT)
        excerpt, reference = reader.read('skills/gg-blender-reference-workflow/SKILL.md')
        from datetime import datetime, timezone
        first['documentation'] = {'source': reference, 'excerpt': excerpt[:1600],
            'retrieved_at': datetime.now(timezone.utc).isoformat(),
            'library_version': {'loaded': first['server_info']['version'],
                                'source': 'ACTUAL_MCP_SERVER_INFO', 'library': first['server_info']['name']}}
        first['integration'] = {'server': 'BUNDLED_GG_BLENDER_STDIO_READ_ONLY', 'source_revision': source_revision,
                                'external_servers': 'NOT_SUPPORTED', 'runtime_blender': 'NOT_CONTACTED',
                                'notifications': 'SERVER_STATIC_LIST_CHANGED_FALSE',
                                'processes_started': 1, 'source_rechecked_before_cache_reuse': True}
        if twice:
            first['repeated_read'] = cache.read(source_revision)
    first['integration']['owned_process_closed'] = session.process.poll() is not None
    first['integration']['reader_closed'] = not session.reader.is_alive()
    return first



def main(argv=None):
    from backend.platform_support import configure_stdio
    configure_stdio()
    arguments = list(sys.argv[1:] if argv is None else argv)
    if arguments and arguments[0] in ('catalog', 'result', 'blender-catalog','blender-call','catalog-evaluate'):
        return discovery_main(arguments)
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='mode',required=True)
    for mode in ('filter','observe'):
        command=sub.add_parser(mode)
        command.add_argument('source')
        command.add_argument('--timeout',type=float,default=10)
        command.add_argument('--max-output-bytes',type=int,default=16384)
        command.add_argument('--cancel-file')
        if mode=='observe':
            command.add_argument('--recovered',action='store_true',
                help='Observe only the exact existing run explicitly selected in the current native read context; no control ownership')
    args=parser.parse_args(argv)
    value=execute(args.mode,path=args.source if args.mode=='filter' else None,
        run_id=args.source if args.mode=='observe' else None,timeout=args.timeout,
        max_output=args.max_output_bytes,cancel_file=args.cancel_file,recovered=getattr(args,'recovered',False))
    print(encoded(value).decode('utf-8'))
    return {'DONE':0,'PARTIAL':3,'TIMEOUT':124,'CANCELLED':130}.get(value['state'],2)


if __name__=='__main__': raise SystemExit(main())
