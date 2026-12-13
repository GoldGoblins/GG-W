"""Native Podman CLI and the actual unprivileged Linux container identity."""
from __future__ import annotations

from functools import lru_cache
import os
import subprocess
import ast
import json
import time
import re
import stat
import platform
from pathlib import Path

from backend.platform_support import executable_path, host_environment
from backend.platform_process import run_bounded


@lru_cache(maxsize=1)
def container_user() -> str:
    if os.name != 'nt':
        return f'{os.getuid()}:{os.getgid()}'
    podman = executable_path('podman')
    values = []
    for flag in ('-u', '-g'):
        result = subprocess.run([podman, 'machine', 'ssh', '--', 'id', flag],
                                env=host_environment(), capture_output=True, timeout=15)
        value = result.stdout.decode('utf-8', errors='strict').strip()
        if result.returncode or not value.isdecimal() or not 0 < int(value) < 2**31:
            raise RuntimeError('PODMAN_UNPRIVILEGED_MACHINE_USER_UNAVAILABLE')
        values.append(str(int(value)))
    return ':'.join(values)


def runtime_status() -> dict:
    """Inspect the running VM and published images; never pull or start one."""
    state = {'running': False, 'rootless': False, 'required_images': {}, 'ready': False}
    try:
        code, output, _, trigger = run_bounded([executable_path('podman'), 'info', '--format', 'json'],
                                             timeout=4, max_output_bytes=256*1024)
        if code or trigger != 'NONE':return state
        info = json.loads(output)
        state.update(running=True, rootless=info['host']['security']['rootless'])
        host = info['host']
        def text(value):
            return value[:200] if isinstance(value, str) and value and not any(ord(c) < 32 for c in value) else None
        distribution = host.get('distribution') if isinstance(host.get('distribution'), dict) else {}
        observed_os, kernel = text(host.get('os')), text(host.get('kernel'))
        state['environment'] = dict(os=observed_os, kernel=kernel,
            distribution=text(distribution.get('distribution')), version=text(distribution.get('version')),
            source='NATIVE_PODMAN_INFO_ENGINE_RESPONSE', observed_at=time.time(),
            kernel_relation='UNKNOWN',
            relation_scope='UNBOUND_ENGINE_RESPONSE; no local PID/namespace or VM provenance',
            reboot_state='UNKNOWN', vendor_update_status='UNKNOWN', security_status='UNKNOWN', action_authority='NONE')
        root = Path(__file__).resolve().parent
        for name, filename, constant in (
                ('safe_tools', 'safe_tool_runner.py', 'IMAGE_ID'),
                ('qml_gate', 'write_runner.py', 'QML_IMAGE_ID'),
                ('local_model', 'local_ai_model_runner.py', 'RUNTIME_IMAGE_ID')):
            tree = ast.parse((root / filename).read_text(encoding='utf-8'))
            value = next(ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign)
                         and any(isinstance(target, ast.Name) and target.id == constant for target in node.targets))
            code, _, _, trigger = run_bounded([executable_path('podman'), 'image', 'exists', value],
                                              timeout=3, max_output_bytes=4096)
            state['required_images'][name] = code == 0 and trigger == 'NONE'
        state['ready'] = bool(state['rootless'] and all(state['required_images'].values()))
    except (OSError, ValueError, KeyError, StopIteration, subprocess.TimeoutExpired):
        pass
    return state


def _client_system():
    return platform.system()


def _local_kernel_release():
    return os.uname().release


def _local_json(arguments, deadline):
    """Fixed local adapter; callers never supply an executable, URI or env."""
    left = deadline - time.monotonic()
    if left <= 0:
        raise TimeoutError('LOCAL_GUEST_DEADLINE')
    environment = host_environment({'PATH':os.environ.get('PATH',''), 'HOME':str(Path.home()), 'LC_ALL':'C'})
    code, output, _, trigger = run_bounded(_native_podman_command(arguments),
        env=environment, timeout=min(1.0,left), max_output_bytes=65536)
    if code or trigger != 'NONE':
        raise ValueError('LOCAL_GUEST_ADAPTER_UNAVAILABLE')
    def unique(pairs):
        value={}
        for key,item in pairs:
            if key in value:raise ValueError('LOCAL_GUEST_DUPLICATE_FIELD')
            value[key]=item
        return value
    return json.loads(output,object_pairs_hook=unique,
        parse_constant=lambda _:(_ for _ in ()).throw(ValueError('LOCAL_GUEST_INVALID_JSON')))


def _native_podman_command(arguments):
    return [executable_path('podman'),'--remote=false',*arguments]


def _local_engine(deadline):
    if _client_system() != 'Linux':
        raise ValueError('LOCAL_GUEST_UNSUPPORTED_PLATFORM')
    info = _local_json(['info','--format','json'],deadline)
    host = info.get('host') if isinstance(info,dict) else None
    if (not isinstance(host,dict) or host.get('os') != 'linux' or host.get('serviceIsRemote') is not False):
        raise ValueError('LOCAL_GUEST_ENGINE_NOT_BOUND')
    return info


def running_guest_choices(*, seconds=3.0):
    """Explicit listing only; ps/info never start an engine, VM or container."""
    result=dict(state='UNAVAILABLE',choices=[],supported_platforms=['LOCAL_LINUX_PODMAN_PROC'],
                observed_at=None,action_authority='NONE')
    try:
        deadline=time.monotonic()+min(3.,max(.01,seconds));_local_engine(deadline)
        rows=_local_json(['ps','--filter','status=running','--format','json'],deadline)
        if not isinstance(rows,list) or len(rows)>64:raise ValueError('LOCAL_GUEST_CATALOG_LIMIT')
        choices=[]
        for row in rows:
            identity=row.get('Id') if isinstance(row,dict) else None
            names=row.get('Names') if isinstance(row,dict) else None
            if (not isinstance(identity,str) or not re.fullmatch('[a-f0-9]{64}',identity)
                    or row.get('State')!='running' or not isinstance(names,list) or not names
                    or not isinstance(names[0],str) or not 1<=len(names[0])<=200):
                raise ValueError('LOCAL_GUEST_CATALOG_INVALID')
            choices.append(dict(id=identity,label=names[0]))
        result.update(state='OBSERVED',choices=choices,observed_at=time.time())
    except (OSError,ValueError,TypeError,KeyError,RecursionError) as error:
        result['error']=str(error) if re.fullmatch('LOCAL_GUEST_[A-Z_]+',str(error)) else 'LOCAL_GUEST_UNAVAILABLE'
    return result


def _inspect_guest(identity,deadline):
    rows=_local_json(['inspect','--type','container',identity],deadline)
    if not isinstance(rows,list) or len(rows)!=1 or not isinstance(rows[0],dict):
        raise ValueError('LOCAL_GUEST_INSPECT_INVALID')
    row=rows[0];state=row.get('State')
    if (row.get('Id')!=identity or not isinstance(state,dict) or state.get('Running') is not True
            or type(state.get('Pid')) is not int or state['Pid']<=1
            or not isinstance(state.get('StartedAt'),str) or len(state['StartedAt'])>80):
        raise ValueError('LOCAL_GUEST_NOT_RUNNING')
    return dict(id=identity,pid=state['Pid'],started_at=state['StartedAt'])


def _fixed_proc_bytes(pid,name,limit):
    path=Path('/proc')/str(pid)/name
    with path.open('rb') as stream:data=stream.read(limit+1)
    if len(data)>limit:raise ValueError('LOCAL_GUEST_PROC_LIMIT')
    return data


def _proc_identity(pid,identity):
    raw=_fixed_proc_bytes(pid,'stat',8192).decode('utf-8')
    fields=raw[raw.rfind(')')+2:].split()
    if len(fields)<20 or not fields[19].isdecimal():raise ValueError('LOCAL_GUEST_PID_UNBOUND')
    cgroup=_fixed_proc_bytes(pid,'cgroup',16384).decode('utf-8')
    if not re.search(r'(?<![a-f0-9])'+identity+r'(?![a-f0-9])',cgroup):
        raise ValueError('LOCAL_GUEST_CGROUP_UNBOUND')
    namespaces={}
    for name in ('pid','mnt','uts','user'):
        target=os.readlink(Path('/proc')/str(pid)/'ns'/name)
        if not re.fullmatch(name+r':\[[0-9]+\]',target):raise ValueError('LOCAL_GUEST_NAMESPACE_UNBOUND')
        namespaces[name]=target
    return dict(pid=pid,start_ticks=fields[19],namespaces=namespaces)


def _guest_root_file(pid,relative,*,presence=False):
    """Only fixed public paths, opened below the native bound process root.

    After the expected proc-root magic link, every directory/file is nofollow;
    guest symlinks cannot redirect this read into a host pathname.
    """
    if relative not in {'etc/os-release','usr/lib/os-release','run/reboot-required'}:
        raise ValueError('LOCAL_GUEST_FILE_NOT_ALLOWED')
    flags=os.O_RDONLY|os.O_DIRECTORY|os.O_CLOEXEC
    descriptor=os.open(Path('/proc')/str(pid)/'root',flags)
    try:
        parts=relative.split('/')
        for part in parts[:-1]:
            child=os.open(part,flags|os.O_NOFOLLOW,dir_fd=descriptor)
            os.close(descriptor);descriptor=child
        fd=os.open(parts[-1],os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC,dir_fd=descriptor)
        try:
            before=os.fstat(fd)
            if not stat.S_ISREG(before.st_mode):raise ValueError('LOCAL_GUEST_NONREGULAR_FILE')
            if presence:return b''
            raw=os.read(fd,8193)
            after=os.fstat(fd)
            if len(raw)>8192 or (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):
                raise ValueError('LOCAL_GUEST_FILE_CHANGED_OR_LIMIT')
            return raw
        finally:os.close(fd)
    finally:os.close(descriptor)


def read_running_guest(identity,*,seconds=3.0):
    """No exec/run/start/SSH: inspect native local PID, fixed proc-root files."""
    result=dict(state='UNAVAILABLE',os=None,kernel=None,kernel_relation='UNKNOWN',observed_at=None,
        supported_platforms=['LOCAL_LINUX_PODMAN_PROC'],action_authority='NONE',sources=[])
    try:
        if not isinstance(identity,str) or not re.fullmatch('[a-f0-9]{64}',identity):
            raise ValueError('LOCAL_GUEST_SELECTION_INVALID')
        deadline=time.monotonic()+min(3.,max(.01,seconds));_local_engine(deadline)
        chosen=_inspect_guest(identity,deadline)
        before=_proc_identity(chosen['pid'],identity)
        distribution=None;release_source=None
        for relative in ('etc/os-release','usr/lib/os-release'):
            try:raw=_guest_root_file(chosen['pid'],relative)
            except (OSError,ValueError):continue
            values={}
            for line in raw.decode('utf-8').splitlines():
                key,sep,value=line.partition('=')
                if sep and key in {'ID','VERSION_ID','PRETTY_NAME'}:values[key]=value.strip().strip('"\'')[:200]
            if values:
                distribution=dict(id=values.get('ID'),version=values.get('VERSION_ID'),name=values.get('PRETTY_NAME'))
                release_source='bound proc-root/'+relative;break
        marker='UNKNOWN'
        if (distribution or {}).get('id') in {'debian','ubuntu'}:
            try:_guest_root_file(chosen['pid'],'run/reboot-required',presence=True);marker='PRESENT'
            except FileNotFoundError:marker='ABSENT'
            except (OSError,ValueError):pass
        if before!=_proc_identity(chosen['pid'],identity) or chosen!=_inspect_guest(identity,deadline):
            raise ValueError('LOCAL_GUEST_CONTEXT_CHANGED')
        stamp=time.time()
        result.update(state='OBSERVED',os='Linux',kernel=_local_kernel_release(),distribution=distribution,
            container_started_at=chosen['started_at'],kernel_relation='SHARED_WITH_LOCAL_HOST_KERNEL',
            provenance=dict(kind='FORCED_LOCAL_ENGINE_NATIVE_PID_CGROUP_NAMESPACES',process=before,
                selection=identity,source='podman --remote=false info/inspect + native /proc',observed_at=stamp),
            restart=dict(state='REQUIRED_BY_LOCAL_MARKER' if marker=='PRESENT' else
                'NO_MARKER_OBSERVED' if marker=='ABSENT' else 'UNKNOWN',marker=marker,
                scope='GUEST_DISTRIBUTION_MARKER_ONLY_NOT_GENERAL_UPDATE_STATUS'),observed_at=stamp,
            sources=[dict(name='Guest local engine/PID/kernel',source='native local Podman + /proc namespace/cgroup',state='OBSERVED',observed_at=stamp),
                dict(name='Guest OS release',source=release_source,state='OBSERVED' if distribution else 'UNKNOWN',observed_at=stamp if distribution else None),
                dict(name='Guest reboot marker',source='bound proc-root/run/reboot-required',state=marker,observed_at=stamp)])
    except (OSError,ValueError,TypeError,KeyError,IndexError,RecursionError,UnicodeError) as error:
        result['error']=str(error) if re.fullmatch('LOCAL_GUEST_[A-Z_]+',str(error)) else 'LOCAL_GUEST_UNAVAILABLE'
    return result
