"""Read the current OS, boot and named local installer markers only.

No command, network, guest start or updater is invoked. Installer markers are
separate observations; their absence never proves an updated or secure system.
"""
from __future__ import annotations

import ctypes
from datetime import datetime, timezone
import os
from pathlib import Path
import sys
import time
import json
import re

SCHEMA = 'gg.runtime-environment.v1'


def _read_windows_version():
    from ctypes import wintypes
    class Version(ctypes.Structure):
        _fields_ = [('size', wintypes.DWORD), ('major', wintypes.DWORD), ('minor', wintypes.DWORD),
                    ('build', wintypes.DWORD), ('platform', wintypes.DWORD), ('service_pack', wintypes.WCHAR * 128)]
    value = Version(); value.size = ctypes.sizeof(value)
    function = ctypes.WinDLL('ntdll').RtlGetVersion
    function.argtypes = [ctypes.POINTER(Version)]; function.restype = ctypes.c_long
    if function(ctypes.byref(value)) != 0:
        raise OSError('RUNNING_VERSION_UNAVAILABLE')
    return dict(os='Windows', kernel=f'{value.major}.{value.minor}.{value.build}',
                version_granularity='MAJOR_MINOR_BUILD_ONLY',full_revision=None,
                source='ntdll.RtlGetVersion(current running kernel)')


def _windows_markers():
    import winreg
    rows = []
    for label, path in (
            ('Windows Update', r'SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired'),
            ('Component Based Servicing', r'SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending')):
        row = dict(name=label, source='HKLM\\' + path, observed_at=time.time())
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path, 0,
                                winreg.KEY_READ | winreg.KEY_WOW64_64KEY):
                row['state'] = 'PRESENT'
        except FileNotFoundError:
            row['state'] = 'ABSENT'
        except OSError:
            row['state'] = 'UNKNOWN'
        rows.append(row)
    return rows


def _linux_distribution():
    # os-release may be a symlink; these fixed native OS files are read as
    # bounded distribution declarations, never as the running kernel version.
    for path in ('/etc/os-release', '/usr/lib/os-release'):
        try:
            with Path(path).open('rb') as stream:
                raw = stream.read(8193)
            if len(raw) > 8192:
                continue
            data = {}
            for line in raw.decode('utf-8').splitlines():
                key, sep, value = line.partition('=')
                if sep and key in {'ID', 'VERSION_ID', 'PRETTY_NAME'}:
                    data[key] = value.strip().strip('"\'')[:200]
            if data:
                return dict(id=data.get('ID'), version=data.get('VERSION_ID'), name=data.get('PRETTY_NAME'),
                            source=path, observed_at=time.time())
        except (OSError, UnicodeError):
            pass
    return dict(id=None, version=None, name=None, source='OS release file unavailable', observed_at=time.time())


def _linux_markers(distribution):
    if distribution.get('id') not in {'debian', 'ubuntu'}:
        return [dict(name='OS installer reboot marker', source='No supported marker scheme for this distribution',
                     state='UNKNOWN', observed_at=time.time())]
    path = Path('/run/reboot-required')
    try:
        path.stat(); state = 'PRESENT'
    except FileNotFoundError:
        state = 'ABSENT'
    except OSError:
        state = 'UNKNOWN'
    return [dict(name='Distribution installer', source=str(path), state=state, observed_at=time.time())]


def validate_selection(value):
    """Only passive known-adapter intent and a chosen local public notice."""
    if value is None:return dict(guest_mode='NONE',guest_id=None,notice_path=None)
    if (not isinstance(value,dict) or set(value)!={'guest_mode','guest_id','notice_path'}
            or value['guest_mode'] not in ('NONE','LIST','READ')):
        raise ValueError('RUNTIME_SELECTION_INVALID')
    identity=value['guest_id']
    if value['guest_mode']=='READ':
        if not isinstance(identity,str) or not re.fullmatch('[a-f0-9]{64}',identity):raise ValueError('RUNTIME_SELECTION_INVALID')
    elif identity is not None:raise ValueError('RUNTIME_SELECTION_INVALID')
    notice=value['notice_path']
    if notice is not None:
        from backend.platform_support import local_file_path
        from backend.workbench_registry import _package_path_syntax
        if not isinstance(notice,str) or len(notice)>2048:raise ValueError('RUNTIME_SELECTION_INVALID')
        notice=str(_package_path_syntax(local_file_path(notice)))
    return dict(guest_mode=value['guest_mode'],guest_id=identity,notice_path=notice)


def snapshot(*, loaded_app_patch=None, application_pid=None, selection=None):
    """Called on existing status workers. The parent's loaded patch is supplied.

    Guest/vendor are unobserved by default. Explicit selections use the closed
    native local adapter or a cited local Source report, never a network fetch.
    """
    began = time.time()
    host = dict(os=None, kernel=None, source='CURRENT_OS_UNAVAILABLE', observed_at=began)
    distribution = None
    markers = []
    try:
        if os.name == 'nt':
            host.update(_read_windows_version())
            markers = _windows_markers()
        else:
            native = os.uname()
            host.update(os=native.sysname, kernel=native.release, source='os.uname(current running kernel)')
            if native.sysname == 'Linux':
                distribution = _linux_distribution()
                markers = _linux_markers(distribution)
    except (OSError, AttributeError, ValueError):
        pass
    host['observed_at'] = time.time()
    boot = dict(value=None, process_started_at=None, parent_started_at=None, source='psutil native boot_time/process and parent create_time',
                observed_at=time.time(), state='UNKNOWN')
    try:
        import psutil
        boot.update(value=psutil.boot_time(), process_started_at=psutil.Process(os.getpid()).create_time(),
                    parent_started_at=psutil.Process(os.getppid()).create_time(), state='OBSERVED')
    except (OSError, RuntimeError, psutil.Error):
        pass
    application = dict(pid=None, started_at=None, observed_at=None, source='APPLICATION_ANCESTOR_NOT_BOUND')
    if type(application_pid) is int and application_pid > 0:
        try:
            if application_pid in [os.getpid(), *(p.pid for p in psutil.Process().parents())]:
                application.update(pid=application_pid, started_at=psutil.Process(application_pid).create_time(),
                    observed_at=time.time(), source='NATIVE_CALLER_ANCESTOR_PROCESS_CREATE_TIME')
        except (OSError, RuntimeError, psutil.Error):
            pass
    reboot = ('REQUIRED_BY_LOCAL_MARKER' if any(r['state'] == 'PRESENT' for r in markers) else
              'NO_MARKER_OBSERVED' if markers and all(r['state'] == 'ABSENT' for r in markers) else 'UNKNOWN')
    vendor = ('Microsoft' if host['os'] == 'Windows' else 'Fedora' if (distribution or {}).get('id') == 'fedora'
              else 'Ubuntu' if (distribution or {}).get('id') == 'ubuntu'
              else 'Debian' if (distribution or {}).get('id') == 'debian' else None)
    references = {'Microsoft':'https://learn.microsoft.com/windows/release-health/',
                  'Fedora':'https://fedoraproject.org/security/', 'Ubuntu':'https://ubuntu.com/security/notices',
                  'Debian':'https://www.debian.org/security/'}
    result = dict(schema=SCHEMA, state='OBSERVED', host=host, distribution=distribution, boot=boot,
        restart=dict(state=reboot, markers=markers, scope='NAMED_LOCAL_INSTALLER_MARKERS_ONLY'),
        guest=dict(state='NOT_OBSERVED', os=None, kernel=None, kernel_relation='UNKNOWN', source=None, observed_at=None),
        vendor_assessment=dict(state='NOT_READ', vendor=vendor, reference=references.get(vendor),
            reference_status='DECLARED_VENDOR_REFERENCE_NOT_FETCHED', observed_at=None,
            update_status='UNKNOWN', security_status='UNKNOWN'),
        loaded_app_patch=loaded_app_patch if type(loaded_app_patch) is int and loaded_app_patch >= 0 else None,
        process=dict(pid=os.getpid(), parent_pid=os.getppid(), source='current native process'),
        application_process=application,
        observed_at=time.time(), action_authority='NONE')
    def stamp(value):
        return datetime.fromtimestamp(value, timezone.utc).isoformat() if value is not None else 'okänd'
    lines = ['KÖRMILJÖ · lästa lokala uppgifter',
        'Körande OS/kernel: ' + str(host['os'] or 'okänd') + ' / ' + str(host['kernel'] or 'okänd'),
        'Källa: ' + host['source'] + ' · kontrolltid ' + stamp(host['observed_at']),
        'OS-start: ' + stamp(boot['value']) + ' · observatörens process start: ' + stamp(boot['process_started_at']),
        'Observatörens förälder start: ' + stamp(boot['parent_started_at']) + ' · native processuppgift, inte källfilens datum.',
        'Desktopförälderns start: ' + stamp(application['started_at']) + ' · ' + application['source']
            + ' · kontrolltid ' + stamp(application['observed_at']),
        'Starttidskälla: ' + boot['source'] + ' · kontrolltid ' + stamp(boot['observed_at']),
        'Omstart: ' + reboot + ' · endast namngivna installer-markörer; ingen allmän uppdaterings-/säkerhetsbedömning.']
    for row in markers:
        lines.append(row['name'] + ': ' + row['state'] + ' · ' + row['source'] + ' · kontrolltid ' + stamp(row['observed_at']))
    if host['os']=='Windows':
        lines.append('Windowsversion: major.minor.build (3 komponenter). Full kumulativ revision ej observerad; ingen fullpatchstatus.')
    lines += ['Gäst: ej läst · delad/separat kernel okänd. Ingen VM/container/SSH startas av denna kontroll.',
        'Leverantörsbesked: ej läst · uppdaterad/säker: okänt · ' + str(references.get(vendor) or 'leverantörsreferens okänd'),
        'Laddad app-patch: ' + (str(result['loaded_app_patch']) if result['loaded_app_patch'] is not None else 'okänd')
            + ' · föräldraprocessens frysta startupvärde, ingen omläsning av patchfil.']
    result['summary_lines'] = lines
    result['sources'] = [dict(name='Running OS/kernel', source=host['source'],
        state='OBSERVED' if host['kernel'] else 'UNKNOWN', observed_at=host['observed_at']),
        dict(name='OS/process start', source=boot['source'], state=boot['state'], observed_at=boot['observed_at']),
        dict(name='Desktop ancestor start', source=application['source'],
             state='OBSERVED' if application['started_at'] is not None else 'UNKNOWN', observed_at=application['observed_at']),
        *[dict(name=m['name'],source=m['source'],state=m['state'],observed_at=m['observed_at']) for m in markers],
        dict(name='Guest OS/kernel/restart', source=None, state='NOT_OBSERVED', observed_at=None),
        dict(name='Vendor update assessment', source=None, state='NOT_READ', observed_at=None)]
    selection=validate_selection(selection)
    if selection['guest_mode']=='LIST':
        from backend.container_platform import running_guest_choices
        result['guest_catalog']=running_guest_choices(seconds=3.)
        lines.append('Explicit lokal gästlista: '+result['guest_catalog']['state']+' · '+result['guest_catalog'].get('error',''))
    elif selection['guest_mode']=='READ':
        from backend.container_platform import read_running_guest
        guest=read_running_guest(selection['guest_id'],seconds=3.);result['guest']=guest
        lines[:]=[line for line in lines if not line.startswith('Gäst:')]
        result['sources']=[s for s in result['sources'] if s['name']!='Guest OS/kernel/restart']+guest['sources']
        if guest['state']=='OBSERVED':
            lines.append('VALD KÖRANDE GÄST · Linux / '+guest['kernel']+' · delad värdkernel: native lokal engine/PID/cgroup/namespace-bunden.')
            lines.append('Gästens OS-deklaration: '+str(guest.get('distribution'))+' · containerstart '+guest['container_started_at'])
            lines.append('Gästens omstart: '+guest['restart']['state']+' · distributionsmarkör, inget allmänt uppdateringsbesked.')
        else:lines.append('Vald gäst ej observerad: '+guest.get('error','UNKNOWN')+' · stöds: lokal Linux Podman/proc; ingen VM/SSH-fallback.')
    if selection['notice_path'] is not None:
        try:
            from backend.runtime_vendor_notice import read_notice
            notice=read_notice(selection['notice_path'],result)
            result['vendor_notice']=notice;lines.extend(notice['summary_lines'])
            lines[:]=[line for line in lines if not line.startswith('Leverantörsbesked: ej läst')]
            result['vendor_assessment']=dict(state=notice['state'],vendor=notice['comparison']['observed_vendor'],
                declared_vendor=notice['assessment']['vendor'],target=notice['assessment']['target'],
                scoped_claim=notice['assessment']['claim'] if notice['matched'] else None,
                source_role=notice['source_role'],source_time_kind=notice['source_time_kind'],
                source_age=notice['source_age'],observed_at=notice['local_read_at'],
                update_status='UNKNOWN',security_status='UNKNOWN',action_authority='NONE')
            result['sources']=[s for s in result['sources'] if s['name']!='Vendor update assessment']
            result['sources'].append(dict(name='Local preserved vendor source',source=notice['source']['origin'],
                state=notice['state'],observed_at=notice['local_read_at']))
        except (OSError,ValueError,TypeError,KeyError,RecursionError):
            result['vendor_notice']=dict(state='UNAVAILABLE_OR_CHANGED',authority='NONE',matched=False,
                update_status='UNKNOWN',security_status='UNKNOWN')
            lines.append('Valt leverantörsunderlag kunde inte bindas/läsas; inget nytt leverantörs- eller säkerhetsbesked.')
    return result


def read_bounded(*, loaded_app_patch=None, selection=None):
    """Existing owned telemetry transport enforces a4s request deadline."""
    from backend.tmog_worker import TmogWorker
    selected=validate_selection(selection)
    deadline = time.monotonic() + 4.0
    worker = None
    try:
        worker = TmogWorker()
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError('RUNTIME_OBSERVATION_START_BUDGET')
        return worker.request('runtime_environment', timeout=remaining, loaded_app_patch=loaded_app_patch,
                              application_pid=os.getpid(),selection=selected)
    except (OSError, ValueError, RuntimeError):
        return unavailable(loaded_app_patch=loaded_app_patch)
    finally:
        if worker is not None:
            worker.close()


def unavailable(*, loaded_app_patch=None):
    return dict(schema=SCHEMA, state='UNAVAILABLE', observed_at=None, last_attempt_at=time.time(),
        guest=dict(state='NOT_OBSERVED', os=None, kernel=None, kernel_relation='UNKNOWN', observed_at=None),
        vendor_assessment=dict(state='NOT_READ', update_status='UNKNOWN', security_status='UNKNOWN', observed_at=None),
        loaded_app_patch=loaded_app_patch, action_authority='NONE',
        summary_lines=['Körmiljö: läsningen misslyckades eller nådde4s-gränsen; inga nya OS-/omstartsuppgifter.',
            'Gäst och delad/separat kernel: okända. Leverantörsbesked: ej läst. Uppdaterad/säker: okänt.',
            'Laddad app-patch: ' + str(loaded_app_patch) + ' · föräldraprocessens frysta startupvärde.'])
