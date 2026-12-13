"""Safe historical FLOW launch conditions, never an execution grant."""
from __future__ import annotations

import json
import hashlib
import math
from pathlib import Path
import re
import time
import tomllib

SCHEMA = 'gg.flow-conditions.v1'
ADAPTER_REVISION = 'gg.flow.conditions.codex-policy.1'
MAX_BYTES = 8192
LIMITS = ('max_calls', 'max_inflight', 'deadline_s', 'timeout_s', 'retries')


def protocol():
    from backend.flow_operator import SCHEMA as operator_schema
    from backend.flow_tui import SCHEMA as service_schema
    return dict(kind='NATIVE_GG_FLOW', operator_schema=operator_schema,
        service_schema=service_schema, durability='NATIVE_SQLITE_RUN_JOB_ATTEMPT',
        cancel_scope='NATIVE_RUN_PENDING_JOBS_AND_OWNED_INFLIGHT_PROCESS_TREE',
        remote_request_cancellation='NOT_PROVEN', mcp_tasks_supported=False,
        tasks_extension='NOT_IMPLEMENTED', tasks_sdk='NOT_USED',
        capability_negotiation='NOT_IMPLEMENTED',
        # Checklist 18.05 reference[0] contains a dated /specification/... URL.
        # Its primary contents/version were not verified in this local lane;
        # a locator date is not a verified MCP Tasks extension or SDK version.
        tasks_source_reference_version='UNKNOWN')


def install(store):
    store.db.execute('''CREATE TABLE IF NOT EXISTS flow_condition_snapshots(
        job_id TEXT NOT NULL REFERENCES jobs(id), attempt INTEGER NOT NULL,
        run_id TEXT NOT NULL REFERENCES runs(id), body TEXT NOT NULL,
        PRIMARY KEY(job_id,attempt))''')


def _encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':'), allow_nan=False)



LAUNCH_SCHEMA = 'gg.flow-model-launch.v1'
_MODEL_ID = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$')


def validated_launch(value, job=None):
    keys={'schema','run_id','job_id','attempt','requested','configured','selection_origin',
          'process_started_at','recorded_at','service_model','service_model_state',
          'service_model_source','observation','authority'}
    if not isinstance(value,dict) or set(value)!=keys or value['schema']!=LAUNCH_SCHEMA:
        raise ValueError('FLOW_MODEL_LAUNCH_INVALID')
    for key in ('run_id','job_id'):
        if not isinstance(value[key],str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:-]{0,127}',value[key]):
            raise ValueError('FLOW_MODEL_LAUNCH_INVALID')
    if (type(value['attempt']) is not int or value['attempt']<1 or
            value['observation']!='TRUSTED_LOCAL_PROCESS_START' or value['authority']!='NONE' or
            value['service_model_source']!='UNTRUSTED_CODEX_EVENT'):
        raise ValueError('FLOW_MODEL_LAUNCH_INVALID')
    if job is not None and (value['job_id']!=job['id'] or value['run_id']!=job['run_id'] or value['attempt']>job['attempts']):
        raise ValueError('FLOW_MODEL_LAUNCH_INVALID')
    for key in ('process_started_at','recorded_at'):
        if type(value[key]) not in (int,float) or not math.isfinite(value[key]) or value[key]<=0:
            raise ValueError('FLOW_MODEL_LAUNCH_INVALID')
    for key in ('requested','configured'):
        obj=value[key]
        if (not isinstance(obj,dict) or set(obj)!={'provider','model','reasoning'} or obj['provider']!='codex'
                or any(v is not None and (not isinstance(v,str) or not _MODEL_ID.fullmatch(v)) for n,v in obj.items() if n!='provider')):
            raise ValueError('FLOW_MODEL_LAUNCH_INVALID')
    origin=value['selection_origin']
    if (not isinstance(origin,dict) or set(origin)!={'model','reasoning'} or
            any(v not in {'REQUESTED','LOCAL_DEFAULT','CLI_DEFAULT_UNKNOWN'} for v in origin.values())):
        raise ValueError('FLOW_MODEL_LAUNCH_INVALID')
    state=value['service_model_state'];model=value['service_model']
    if (state not in {'REPORTED','UNKNOWN','CONFLICTING'} or
            (state=='REPORTED' and (not isinstance(model,str) or not _MODEL_ID.fullmatch(model))) or
            (state!='REPORTED' and model is not None)):
        raise ValueError('FLOW_MODEL_LAUNCH_INVALID')
    return value


def model_launch_view(store, job, limit=24):
    with store._lock:
        rows=store.db.execute('SELECT attempt,body FROM flow_condition_snapshots WHERE job_id=? ORDER BY attempt DESC LIMIT ?',
                              (job['id'],limit+1)).fetchall()
    values=[]
    for row in rows[:limit]:
        try:
            body=json.loads(row['body']);saved=_validated(body,job)
            launch=validated_launch(saved['model_launch'],job) if saved and saved.get('model_launch') else None
        except (ValueError,TypeError,KeyError):
            launch=None
        values.append(dict(attempt=row['attempt'],launch=launch,state='PROCESS_START_OBSERVED' if launch else 'UNKNOWN'))
    current=next((v['launch'] for v in values if v['attempt']==job['attempts']),None)
    return dict(schema=LAUNCH_SCHEMA,current_attempt=job['attempts'],current=current,
                current_state='PROCESS_START_OBSERVED' if current else 'UNKNOWN',attempts=values,
                truncated=len(rows)>limit,full_history='events',authority='NONE')


def _validated(value, job):
    keys={'schema','observation','observed_at','run_id','job_id','attempt','provider','model',
        'reasoning','resolved_model_revision','role','stage','limits','expires_at',
        'dispatch_calls','scope_basis','authority','current_approval','policy','protocol',
        'adapter_revision','instructions_sha256'}
    if not isinstance(value,dict) or set(value)-{'model_launch'}!=keys:
        return None
    if (value['schema']!=SCHEMA or value['job_id']!=job['id'] or value['run_id']!=job['run_id']
            or type(value['attempt']) is not int or not 1<=value['attempt']<=job['attempts']
            or value['provider']!='codex' or value['role'] not in ('planner','worker','reviewer','integrator')
            or value['stage'] not in ('collection','analysis','decision','action','verification')
            or value['observation']!='HISTORICAL_NATIVE_DISPATCH_CONDITIONS'
            or value['scope_basis']!='SAVED_RUN_REQUEST_JOB_PROMPT_AND_PREREQUISITES'
            or value['authority']!='NONE' or value['current_approval']!='NOT_REVALIDATED'
            or value['resolved_model_revision']!='UNKNOWN'
            or value['adapter_revision']!=ADAPTER_REVISION
            or not isinstance(value['instructions_sha256'],str)
            or re.fullmatch(r'[0-9a-f]{64}',value['instructions_sha256']) is None
            or any(not isinstance(value[k],str) or len(value[k])>256
                or any(ord(c)<32 for c in value[k]) for k in ('model','reasoning'))):
        return None
    for key in ('observed_at','expires_at'):
        if type(value[key]) not in (int,float) or not math.isfinite(value[key]) or value[key]<0:
            return None
    if type(value['dispatch_calls']) is not int or value['dispatch_calls']<0:
        return None
    limits=value['limits']
    if (not isinstance(limits,dict) or set(limits)!=set(LIMITS)
            or any(type(n) not in (int,float) or not math.isfinite(n)
                   or n<(0 if k=='retries' else 1) for k,n in limits.items())):
        return None
    policy=value['policy']
    choices=dict(observation={'CONFIGURATION_AT_NATIVE_DISPATCH'},
        native_preflight={'PASSED_BEFORE_DISPATCH_RECEIPT'},
        read_scope={'SELECTED_TEXT_AND_TRUSTED_RUNTIME','WORKSPACE_AND_TRUSTED_RUNTIME'},
        source_writes={'SANDBOX_DENY_CONFIGURED','UNKNOWN'},
        tool_network={'SANDBOX_DENY_CONFIGURED','UNKNOWN'},
        model_connection={'HOST_MODEL_CONNECTION_REQUIRES_CURRENT_TASK_APPROVAL'},
        source_program_execution={'PROHIBITED_BY_INSTRUCTIONS_ONLY'},
        command_execution={'SANDBOXED_COMMAND_TOOL_MAY_BE_AVAILABLE'},
        unified_exec_disabled={'NOT_PROVEN'},mcp_servers={'EMPTY_CONFIGURED','UNKNOWN'})
    if (not isinstance(policy,dict) or set(policy)!=set(choices)|{
            'workspace_read_configured','readable_root_count','authentication_home_denied'}
            or any(type(policy[k]) is not str or policy[k] not in allowed for k,allowed in choices.items())
            or any(type(policy[k]) is not bool for k in ('workspace_read_configured','authentication_home_denied'))
            or type(policy['readable_root_count']) is not int or not 0<=policy['readable_root_count']<=128):
        return None
    if 'model_launch' in value:
        try: validated_launch(value['model_launch'],job)
        except (ValueError,TypeError): return None
    native=value['protocol']
    expected=protocol()
    if not isinstance(native,dict) or set(native)!=set(expected):
        return None
    for key,expected_value in expected.items():
        if key in ('operator_schema','service_schema'):
            prefix='gg.flow-operator.v' if key=='operator_schema' else 'gg.flow-tui.v'
            if not isinstance(native[key],str) or re.fullmatch(re.escape(prefix)+r'[1-9][0-9]{0,3}',native[key]) is None:
                return None
        elif type(native[key]) is not type(expected_value) or native[key]!=expected_value:
            return None
    return value


def _policy_view(provider, policy, workspace, selected):
    """Whitelist actual configuration, without saving paths, argv or environment.

    The native adapter calls this after its preflight and builds its launch argv
    from the same policy value. Configured restrictions are not a claim that all
    tools are disabled or that instruction-only rules are sandbox enforcement.
    """
    config = {}
    index = 0
    while index < len(policy):
        if policy[index] == '-c':
            key, raw = policy[index + 1].split('=', 1)
            config[key] = tomllib.loads('v=' + raw)['v']
            index += 2
        elif policy[index] == '--strict-config':
            index += 1
        else:
            raise ValueError('FLOW_CONDITIONS_POLICY_UNKNOWN')
    name = config.get('default_permissions')
    permissions = config.get('permissions.' + name, {}) if isinstance(name, str) else {}
    filesystem = permissions.get('filesystem', {})
    network = permissions.get('network', {})
    if not isinstance(filesystem, dict) or not isinstance(network, dict):
        raise ValueError('FLOW_CONDITIONS_POLICY_UNKNOWN')
    closed = (filesystem.get(':root') == 'deny'
              and all(value in ('read', 'deny') for value in filesystem.values()))
    return dict(observation='CONFIGURATION_AT_NATIVE_DISPATCH',
        native_preflight='PASSED_BEFORE_DISPATCH_RECEIPT',
        read_scope='SELECTED_TEXT_AND_TRUSTED_RUNTIME' if selected else 'WORKSPACE_AND_TRUSTED_RUNTIME',
        workspace_read_configured=filesystem.get(str(Path(workspace).resolve())) == 'read',
        readable_root_count=sum(value == 'read' for value in filesystem.values()),
        source_writes='SANDBOX_DENY_CONFIGURED' if closed else 'UNKNOWN',
        tool_network='SANDBOX_DENY_CONFIGURED' if network.get('enabled') is False else 'UNKNOWN',
        authentication_home_denied=filesystem.get(str(provider.codex_home.resolve())) == 'deny',
        model_connection='HOST_MODEL_CONNECTION_REQUIRES_CURRENT_TASK_APPROVAL',
        source_program_execution='PROHIBITED_BY_INSTRUCTIONS_ONLY',
        command_execution='SANDBOXED_COMMAND_TOOL_MAY_BE_AVAILABLE',
        unified_exec_disabled='NOT_PROVEN',
        mcp_servers='EMPTY_CONFIGURED' if config.get('mcp_servers') == {} else 'UNKNOWN')


class NativeConditions:
    """In-process producer receipt; wire JSON cannot construct this callback."""
    def __init__(self, store, job, run):
        self.store, self.job, self.run = store, job, run

    def capture(self, provider, policy, *, workspace, model, reasoning, instructions, selected=False):
        from backend.flow_providers import CodexProvider
        if not isinstance(provider, CodexProvider) or provider.id != self.job['provider']:
            return False
        body = dict(schema=SCHEMA, observation='HISTORICAL_NATIVE_DISPATCH_CONDITIONS',
            observed_at=time.time(), run_id=self.run['id'], job_id=self.job['id'],
            attempt=self.job['attempts'], provider=provider.id, model=model,
            reasoning=reasoning, resolved_model_revision='UNKNOWN',
            adapter_revision=ADAPTER_REVISION,
            instructions_sha256=hashlib.sha256(instructions.encode('utf-8')).hexdigest(),
            role=self.job['role'], stage=self.job.get('stage', 'analysis'),
            limits={key:self.run['config'][key] for key in LIMITS},
            expires_at=self.run['expires'], dispatch_calls=self.run['calls'],
            scope_basis='SAVED_RUN_REQUEST_JOB_PROMPT_AND_PREREQUISITES',
            authority='NONE', current_approval='NOT_REVALIDATED',
            policy=_policy_view(provider, policy, workspace, selected), protocol=protocol())
        def write():
            current = self.store.job(self.job['id'])
            run = self.store.run(self.run['id'])
            if (not current or current['run_id'] != self.run['id']
                    or current['state'] != 'RUNNING'
                    or current['attempts'] != self.job['attempts']
                    or current['lease'] != self.job['lease']
                    or current['spec'] != self.job['spec']
                    or current['lease_until'] <= time.time()
                    or run['generation'] != self.run['generation']
                    or run['config'] != self.run['config']
                    or run['request'] != self.run['request']
                    or run['scope'] != self.run['scope']
                    or run['state'] not in ('RUNNING', 'PAUSED')
                    or run['expires'] <= time.time()):
                return False
            previous = self.store.db.execute('SELECT body FROM flow_condition_snapshots WHERE job_id=? AND attempt=?',
                (self.job['id'], self.job['attempts'])).fetchone()
            # One immutable receipt per actual claimed attempt. A later caller
            # cannot overwrite it or manufacture a new observation timestamp.
            if previous:
                return False
            # Claims carry the raw persisted row; role-specific/default stage
            # is decoded only by the Store projection. Persist that exact stage.
            body.update(role=current['role'],stage=current['stage'],
                        dispatch_calls=run['calls'],observed_at=time.time())
            encoded = _encoded(body)
            if len(encoded.encode('utf-8')) > MAX_BYTES:
                raise ValueError('FLOW_CONDITIONS_LIMIT')
            self.store.db.execute('INSERT INTO flow_condition_snapshots VALUES(?,?,?,?)',
                (self.job['id'], self.job['attempts'], self.run['id'], encoded))
            return True
        return self.store._tx(write)

    def confirm_launch(self, observation, *, model, reasoning, result):
        # Only the native helper's Popen receipt can reach this callback. Saved
        # policy/configuration alone is never upgraded to an observed start.
        if (not isinstance(observation,dict) or set(observation)!={'process_started_at'} or
                type(observation['process_started_at']) not in (int,float) or
                not math.isfinite(observation['process_started_at']) or
                not 0<observation['process_started_at']<=time.time()+5):
            return False
        requested=dict(provider=self.job['provider'],model=self.job.get('model') or None,
                       reasoning=self.run['config'].get('reasoning') or None)
        state=result.get('service_model_state','UNKNOWN')
        body=dict(schema=LAUNCH_SCHEMA,run_id=self.run['id'],job_id=self.job['id'],attempt=self.job['attempts'],
            requested=requested,configured=dict(provider='codex',model=model or None,reasoning=reasoning or None),
            selection_origin={key:'REQUESTED' if requested[key] else 'LOCAL_DEFAULT' if value else 'CLI_DEFAULT_UNKNOWN'
                              for key,value in (('model',model),('reasoning',reasoning))},
            process_started_at=observation['process_started_at'],recorded_at=time.time(),
            service_model=result.get('service_model') if state=='REPORTED' else None,
            service_model_state=state,service_model_source='UNTRUSTED_CODEX_EVENT',
            observation='TRUSTED_LOCAL_PROCESS_START',authority='NONE')
        validated_launch(body,self.job)
        def write():
            row=self.store.db.execute('SELECT body FROM flow_condition_snapshots WHERE job_id=? AND attempt=?',
                                     (self.job['id'],self.job['attempts'])).fetchone()
            if not row:return False
            saved=json.loads(row['body'])
            if saved.get('model_launch'):return False
            # Old authority is not consulted: this is a late historical receipt,
            # not a new job or permission. Attempt/run identity remains exact.
            current=self.store.job(self.job['id'])
            if not current or current['run_id']!=self.run['id'] or _validated(saved,current) is None:
                return False
            saved['model_launch']=body
            encoded=_encoded(saved)
            if len(encoded.encode('utf-8'))>MAX_BYTES:raise ValueError('FLOW_CONDITIONS_LIMIT')
            self.store.db.execute('UPDATE flow_condition_snapshots SET body=? WHERE job_id=? AND attempt=?',
                                 (encoded,self.job['id'],self.job['attempts']))
            self.store.db.execute('INSERT INTO flow_events(run_id,job_id,attempt,kind,state,created) VALUES(?,?,?,?,?,?)',
                (self.run['id'],self.job['id'],self.job['attempts'],'MODEL_PROCESS_STARTED',current['state'],time.time()))
            return True
        return self.store._tx(write)


def public_view(store, job):
    """Pure bounded SELECT. Current protocol is separate from historical data."""
    run = store.run(job['run_id'])
    with store._lock:
        row = store.db.execute('SELECT body FROM flow_condition_snapshots WHERE job_id=? ORDER BY attempt DESC LIMIT 1',
                               (job['id'],)).fetchone()
    saved = None
    if row and isinstance(row['body'],str) and len(row['body'].encode('utf-8')) <= MAX_BYTES:
        try:
            saved = _validated(json.loads(row['body']),job)
        except (ValueError, TypeError):
            pass
    result=job.get('result')
    origin=result.get('flow_origin',{}) if isinstance(result,dict) else {}
    return dict(schema=SCHEMA, execution_authority='NONE', current_approval='NOT_REVALIDATED',
        saved_run_conditions=dict(limits={key:run['config'][key] for key in LIMITS},
            expires_at=run['expires'], role=job['role'], stage=job.get('stage', 'analysis'),
            scope_basis='SAVED_RUN_REQUEST_JOB_PROMPT_AND_PREREQUISITES'),
        historical_status='RECORDED_AT_NATIVE_DISPATCH' if saved else 'UNKNOWN',
        historical_execution=saved,
        observed_attempt=saved['attempt'] if saved else None,
        current_attempt=job['attempts'],
        matches_current_attempt=bool(saved and saved['attempt'] == job['attempts']),
        cache_reuse_without_new_launch=origin.get('kind') == 'SOURCE_CACHE_REUSED',
        current_protocol=protocol(), current_provider_policy='NOT_REVALIDATED')
