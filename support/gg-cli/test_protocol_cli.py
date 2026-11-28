#!/usr/bin/env python3
"""Manual Windows acceptance of the exported CLI against the installed core.

No downloads, desktop imports, providers, persistent user profiles or API-only
success shortcuts. Real protected ceremony commands run in separate processes.
Four finite foreground processes then form a loopback committee, and the same
profiles/genesis are cold-started again. A fifth LIGHT process checks an
authenticated relay and a certified empty account. A payment is not signed:
review/sign requires an interactive CLI session retaining its live review.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

PROJECT = Path(__file__).resolve().parents[2]
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))
from backend.test_artifact_budget import ArtifactBudget

CAP = 512 * 1024**2
MIN_FREE = 10 * 1024**3
FRAME_CAP = 1024 * 1024
OUTPUT_CAP = 16 * 1024**2


def load_release():
    spec = importlib.util.spec_from_file_location('gg_cli_acceptance_release', Path(__file__).with_name('build_release.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def public_code(error):
    value = str(error)
    return value if re.fullmatch(r'[A-Z][A-Z0-9_]{1,100}', value) else type(error).__name__


def certified_ready(value):
    # NODE_STARTED completes a plan without extras. READY completes its
    # requested services. Neither stage alone proves a native certificate.
    height=value.get('certificate_height')
    return bool(value.get('node_ready') and type(height) is int and height>0
        and value.get('connection_state')=='CONNECTED'
        and value.get('operator_start',{}).get('state') in ('NODE_STARTED','READY'))


def isolated_environment(root, tools):
    root, tools = Path(root).absolute(), Path(tools).absolute()
    env = os.environ.copy()
    for name in ('PYTHONPATH', 'PYTHONHOME', 'GG_WORKSPACE', 'GG_TERMINAL_STATE_ROOT', 'GG_TERMINAL_DATA_ROOT'):
        env.pop(name, None)
    env.update(PYTHONUTF8='1', PYTHONDONTWRITEBYTECODE='1', GG_CONSENSUS_TOOLS=str(tools),
        GG_DATA_HOME=str(root/'data-home'), XDG_DATA_HOME=str(root/'xdg-data'),
        XDG_STATE_HOME=str(root/'xdg-state'), XDG_CACHE_HOME=str(root/'cache'),
        GG_TERMINAL_STATE_ROOT=str(root/'terminal-state'), GG_TERMINAL_DATA_ROOT=str(root/'terminal-data'),
        GG_DESKTOP_STATE_ROOT=str(root/'terminal-state'), GG_DESKTOP_DATA_ROOT=str(root/'terminal-data'),
        LOCALAPPDATA=str(root/'local-app-data'), APPDATA=str(root/'roaming-app-data'))
    return env


def free_ports(count):
    sockets = []
    try:
        for _ in range(count):
            value = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            value.bind(('127.0.0.1', 0)); sockets.append(value)
        return [value.getsockname()[1] for value in sockets]
    finally:
        for value in sockets:
            value.close()


def canonical(path, value):
    with Path(path).open('xb') as stream:
        stream.write(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode())


def usage(root):
    """Sample live logical bytes; tolerate only files removed by compaction."""
    total = 0; stack = [Path(root)]
    while stack:
        path = stack.pop()
        try:
            entries = list(os.scandir(path))
        except FileNotFoundError:
            continue
        for entry in entries:
            try:
                # Windows DirEntry.stat may report st_nlink=0; os.stat
                # supplies the real hard-link count required by this budget.
                info = os.stat(entry.path, follow_symlinks=False)
            except FileNotFoundError:
                continue
            if entry.is_symlink() or getattr(info, 'st_file_attributes', 0) & 0x400:
                raise ValueError('ACCEPTANCE_REPARSE_REFUSED')
            if entry.is_dir(follow_symlinks=False):
                stack.append(Path(entry.path))
            elif entry.is_file(follow_symlinks=False) and info.st_nlink == 1:
                total += info.st_size
            else:
                raise ValueError('ACCEPTANCE_NONREGULAR_ARTIFACT')
            if total > CAP:
                raise ValueError('ACCEPTANCE_STORAGE_CAP')
    if shutil.disk_usage(root).free < MIN_FREE:
        raise ValueError('ACCEPTANCE_FREE_SPACE')
    return total


class Capture:
    """Drain bounded output into RAM; retain public numeric summaries only."""
    def __init__(self, argv, *, cwd, env):
        flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP if os.name == 'nt' else 0
        self.process = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=flags)
        self.lock = threading.Lock(); self.bytes = 0; self.frames = 0
        self.latest = None; self.summary = None; self.codes = set(); self.output_error = ''
        self.heights = []; self.high_blocks = 0; self.ready_seen = False; self.account_proven = False
        self.threads = [threading.Thread(target=self._drain, args=(stream, stdout), daemon=True)
            for stream,stdout in ((self.process.stdout,True),(self.process.stderr,False))]
        for thread in self.threads:
            thread.start()

    def _drain(self, stream, stdout):
        try:
            while raw := stream.readline(FRAME_CAP + 1):
                with self.lock:
                    self.bytes += len(raw)
                    if len(raw) > FRAME_CAP or self.bytes > OUTPUT_CAP:
                        self.output_error = 'ACCEPTANCE_OUTPUT_CAP'
                if self.output_error:
                    continue
                try:
                    value = json.loads(raw) if stdout else None
                except (ValueError, UnicodeError):
                    value = None
                with self.lock:
                    if isinstance(value, dict):
                        self.frames += 1; self.latest = value
                        code = value.get('error')
                        if isinstance(code,str) and re.fullmatch(r'[A-Z][A-Z0-9_]{1,100}', code):self.codes.add(code)
                        if value.get('schema') == 'gg.terminal.foreground.v1':
                            self.summary = value
                            height = value.get('certificate_height')
                            if type(height) is int and height > 0:
                                if not self.heights or height != self.heights[-1]:self.heights.append(height)
                                self.heights = self.heights[-256:]
                            self.high_blocks = max(self.high_blocks, int(value.get('certified_blocks') or 0))
                            self.ready_seen |= certified_ready(value)
                            self.account_proven |= any(row.get('profile')=='CliLightPay' and row.get('exists') is False
                                and row.get('certificate_height') and row.get('verification_scope')=='SDK_CERTIFIED_ACCOUNT_MEMBERSHIP_OR_ABSENCE_NOT_FULL_HISTORY_REPLAY'
                                for row in value.get('own_accounts',[]))
                    elif not stdout:
                        self.codes.update(re.findall(rb'\b(?:GG|TERMINAL)_[A-Z0-9_]{1,80}\b', raw.decode('utf-8','replace').encode()))
        except (OSError, ValueError, TypeError):
            with self.lock:self.output_error = 'ACCEPTANCE_OUTPUT_INVALID'
        finally:
            stream.close()

    def finish(self):
        for thread in self.threads:thread.join(3)
        if any(thread.is_alive() for thread in self.threads):raise ValueError('ACCEPTANCE_OUTPUT_READER_PENDING')
        if self.output_error:raise ValueError(self.output_error)
        if self.process.returncode != 0:
            codes = [value.decode() if isinstance(value,bytes) else value for value in self.codes]
            raise ValueError(sorted(codes)[0] if codes else 'ACCEPTANCE_CLI_NONZERO')
        return self.latest

    def metrics(self):
        with self.lock:
            summary = self.summary or {}
            return dict(ready=self.ready_seen, minimum_height=min(self.heights,default=0), maximum_height=max(self.heights,default=0),
                certified_blocks=self.high_blocks, stdout_frames=self.frames, output_bytes=self.bytes,
                node_role=summary.get('node_role'), consensus_signing=summary.get('consensus_signing'),
                node_state=summary.get('state'),connection_state=summary.get('connection_state'),
                operator_start=summary.get('operator_start',{}).get('state'),
                last_error=summary.get('last_error') if re.fullmatch(r'(?:GG|TERMINAL)_[A-Z0-9_]{1,100}',str(summary.get('last_error',''))) else None,
                authenticated_peers=summary.get('authenticated_peers'), account_absence_proven=self.account_proven,
                returncode=self.process.poll())


class Acceptance:
    def __init__(self, root, tools, budget, duration):
        self.root=Path(root);self.package=self.root/'exported';self.package.mkdir()
        entries=load_release().reviewed_entries(PROJECT)
        digest=hashlib.sha256()
        for name,raw in sorted(entries.items()):
            path=self.package/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
            digest.update(name.encode()+b'\0'+raw)
        self.source_version='reviewed_entries SHA-256 '+digest.hexdigest()
        self.env=isolated_environment(self.root,tools);self.budget=budget;self.duration=duration
        self.launcher=self.package/'gg-cli.py';self.ceremony=self.root/'ceremony';self.ceremony.mkdir()
        self.deadline=time.monotonic()+840;self.processes=[];self.checks=[];self.peak_sampled_bytes=0
        self.command_count=0;self.last_storage=0;self.cycles=[];self.forced=[]
        self.owned_children={}

    def checkpoint(self):
        if time.monotonic() >= self.deadline:raise ValueError('ACCEPTANCE_WALL_TIME_LIMIT')
        for item in self.processes:
            if item.output_error:raise ValueError(item.output_error)
        if time.monotonic()-self.last_storage >= 2:
            self.peak_sampled_bytes=max(self.peak_sampled_bytes,usage(self.root));self.last_storage=time.monotonic()
            import psutil
            for item in self.processes:
                if item.process.poll() is not None:continue
                try:
                    for child in psutil.Process(item.process.pid).children(recursive=True):
                        self.owned_children[(child.pid,child.create_time())]=child
                except psutil.NoSuchProcess:pass

    def command(self, command, **args):
        self.command_count += 1
        return self.execute([str(self.launcher),'--json','--command',command,'--args',json.dumps(args,separators=(',',':'))])

    def execute(self, argv):
        self.checkpoint()
        item=Capture([sys.executable,'-X','utf8','-B',*argv],cwd=self.package,env=self.env)
        self.processes.append(item);until=min(self.deadline,time.monotonic()+45)
        while item.process.poll() is None:
            self.checkpoint()
            if time.monotonic() >= until:raise ValueError('ACCEPTANCE_COMMAND_TIMEOUT')
            time.sleep(.1)
        return item.finish()

    def foreground(self, plan, duration=None):
        item=Capture([sys.executable,'-X','utf8','-B',str(self.launcher),'--json','--foreground',
            '--duration-seconds',str(duration or self.duration),'--command','protocol.run','--args',json.dumps({'path':str(plan)})],
            cwd=self.package,env=self.env)
        self.processes.append(item)
        return item

    def prepare(self):
        if os.name != 'nt':raise ValueError('ACCEPTANCE_WINDOWS_DPAPI_REQUIRED')
        ports=free_ports(11);p=lambda name:str(self.ceremony/name)
        self.command('protocol.context_create',path=p('context.json'))
        for index in range(4):
            letter=chr(65+index)
            self.command('protocol.owner_create',profile='CliOwner'+letter,label='CLI owner '+letter,host='127.0.0.1',
                port=ports[index*2],allowed_cidr='127.0.0.0/8')
            self.command('protocol.validator_create',owner_profile='CliOwner'+letter,profile='CliVote'+letter,
                account_profile='CliGov'+letter,label='CLI validator '+letter,p2p_port=ports[index*2+1])
            self.command('protocol.validator_invite_export',profile='CliVote'+letter,path=p(f'validator-{index}.json'))
            self.command('protocol.initial_producer_export',owner_profile='CliOwner'+letter,profile='CliVote'+letter,
                context_path=p('context.json'),producer_slot=0,label='CLI producer '+letter,platform='windows',path=p(f'producer-{index}.json'))
        recipe=[str(self.package/'support/dagoblin/prepare_protocol_ceremony.py'),'--context',p('context.json'),
            '--policy',str(self.package/'support/dagoblin/protocol-testnet-policy.example.json')]
        for index in range(4):recipe+=['--validator-invite',p(f'validator-{index}.json'),'--producer-invite',p(f'producer-{index}.json')]
        self.execute([*recipe,'--output',p('genesis-spec.json')])
        self.command('protocol.genesis_assemble',spec_path=p('genesis-spec.json'),path=p('pin.json'))
        review=self.command('protocol.genesis_review',path=p('pin.json'))
        if review.get('validator_count') != 4 or review.get('environment') != 'TESTNET':raise ValueError('ACCEPTANCE_GENESIS_REVIEW')
        for index in range(4):
            letter=chr(65+index)
            self.command('protocol.genesis_endorse',owner_profile='CliOwner'+letter,profile='CliVote'+letter,
                pin_path=p('pin.json'),path=p(f'endorsement-{index}.json'))
        recipe=[str(self.package/'support/dagoblin/prepare_protocol_ceremony.py'),'bootstrap','--pin',p('pin.json')]
        for index in range(4):recipe+=['--validator-invite',p(f'validator-{index}.json'),'--endorsement',p(f'endorsement-{index}.json')]
        self.execute([*recipe,'--output',p('bootstrap-spec.json')])
        self.command('protocol.bootstrap_assemble',spec_path=p('bootstrap-spec.json'),path=p('bootstrap.json'))
        self.command('protocol.bootstrap_review',path=p('bootstrap.json'))
        self.command('protocol.owner_create',profile='CliLightOwner',label='CLI light owner',host='127.0.0.1',port=ports[8],allowed_cidr='127.0.0.0/8')
        self.command('protocol.client_create',owner_profile='CliLightOwner',profile='CliLight',bootstrap_path=p('bootstrap.json'),
            label='CLI LIGHT',role='LIGHT',path=p('light-client.json'))
        self.command('protocol.account_create',profile='CliLightPay',label='CLI empty light account')
        self.command('protocol.relay_endpoint_export',owner_profile='CliOwnerA',profile='CliVoteA',bootstrap_path=p('bootstrap.json'),
            host='127.0.0.1',port=ports[9],path=p('relay.json'))
        relay=dict(endpoint_path='relay.json',client_card_paths=['light-client.json'],policy=dict(accept_operations=False,accept_accounts=False))
        canonical(self.ceremony/'first-options.json',dict(producer=True,mining=dict(producer_slot=0,duration_seconds=5),relay=relay))
        canonical(self.ceremony/'restart-options.json',dict(relay=relay))
        canonical(self.ceremony/'light-options.json',dict(account_profiles=['CliLightPay']))
        for index in range(4):
            letter=chr(65+index)
            options={'options_path':p('first-options.json')} if index==0 else {}
            self.command('protocol.start_plan',owner_profile='CliOwner'+letter,profile='CliVote'+letter,
                bootstrap_path=p('bootstrap.json'),role='VALIDATOR',output_dir=p(f'node-{index}'),**options)
        self.command('protocol.start_plan',owner_profile='CliOwnerA',profile='CliVoteA',bootstrap_path=p('bootstrap.json'),
            role='VALIDATOR',output_dir=p('node-0-restart'),options_path=p('restart-options.json'))
        self.command('protocol.start_plan',owner_profile='CliLightOwner',profile='CliLight',bootstrap_path=p('bootstrap.json'),
            role='LIGHT',endpoint_path=p('relay.json'),output_dir=p('light'),options_path=p('light-options.json'))
        self.pin_bytes=(self.ceremony/'pin.json').read_bytes()
        self.checks.append(dict(name='process_per_command_ceremony',status='PASS',detail=f'{self.command_count} real exported CLI commands; four protected voters; native TESTNET review; all initial operators endorsed.'))
        print(json.dumps(dict(event='CEREMONY_VERIFIED',cli_commands=self.command_count),separators=(',',':')),flush=True)
        self.budget.check_budget()

    def cycle(self, restart=False):
        nodes=[self.foreground(self.ceremony/('node-0-restart' if restart and index==0 else f'node-{index}')/'run.json') for index in range(4)]
        until=time.monotonic()+50
        while not all(item.metrics()['ready'] for item in nodes):
            self.checkpoint()
            for item in nodes:
                if item.process.poll() is not None:item.finish();raise ValueError('ACCEPTANCE_NODE_ENDED_BEFORE_READY')
            if time.monotonic()>=until:raise ValueError('ACCEPTANCE_QUORUM_TIMEOUT')
            time.sleep(.25)
        light=self.foreground(self.ceremony/'light/run.json',duration=30)
        # The owned duration stops every service, thread, transport and journal.
        while any(item.process.poll() is None for item in (*nodes,light)):
            self.checkpoint();time.sleep(.25)
        for item in (*nodes,light):item.finish()
        metrics=dict(restart=restart,nodes=[item.metrics() for item in nodes],light=light.metrics())
        self.cycles.append(metrics)
        if not all(row['maximum_height']>row['minimum_height']>0 and row['ready'] for row in metrics['nodes']):
            raise ValueError('ACCEPTANCE_CERTIFIED_PROGRESS')
        if not metrics['light']['ready'] or metrics['light']['node_role']!='LIGHT' or metrics['light']['consensus_signing'] is not False:
            raise ValueError('ACCEPTANCE_LIGHT_READINESS')
        if not metrics['light']['account_absence_proven']:raise ValueError('ACCEPTANCE_LIGHT_ACCOUNT_PROOF')
        if restart and any(metrics['nodes'][index]['maximum_height']<=self.cycles[0]['nodes'][index]['maximum_height'] for index in range(4)):
            raise ValueError('ACCEPTANCE_RESTART_CERTIFICATE_PROGRESS')
        if (self.ceremony/'pin.json').read_bytes()!=self.pin_bytes:raise ValueError('ACCEPTANCE_GENESIS_CHANGED')
        self.budget.check_budget()
        self.checks.append(dict(name='cold_restart' if restart else 'four_foreground_nodes',status='PASS',
            detail=f'4 separate --foreground --duration-seconds {self.duration} CLI processes; certificate maxima '+
                ','.join(str(row['maximum_height']) for row in metrics['nodes'])+'; certified block counts '+
                ','.join(str(row['certified_blocks']) for row in metrics['nodes'])+'; normal exit 0; same genesis.'))
        self.checks.append(dict(name='light_relay_restart' if restart else 'light_authenticated_relay',status='PASS',
            detail='Separate CLI LIGHT process; no consensus vote; authenticated relay; native-certified account absence; normal finite stop.'))
        print(json.dumps(dict(event='CYCLE_VERIFIED',restart=restart,certificate_height=min(row['maximum_height'] for row in metrics['nodes']),
            certified_blocks=min(row['certified_blocks'] for row in metrics['nodes'])),separators=(',',':')),flush=True)

    def reopen(self):
        for index in range(4):
            letter=chr(65+index)
            account=self.command('protocol.account_open',profile='CliGov'+letter)
            if account.get('signed_batches')!=0:raise ValueError('ACCEPTANCE_UNEXPECTED_ACCOUNT_SIGNATURE')
            self.command('protocol.validator_open',profile='CliVote'+letter)
        self.checks.append(dict(name='protected_journal_reopen',status='PASS',detail='All four governance accounts and validator profiles reopened in new CLI processes after stop; no payment signatures created.'))

    def cleanup(self):
        # Natural finite stop is primary. Fallback affects only descendants of
        # Popen objects this harness created, with PID/create-time verification.
        import psutil
        until=min(self.deadline+45,time.monotonic()+self.duration+40)
        while any(item.process.poll() is None for item in self.processes) and time.monotonic()<until:
            time.sleep(.2)
        for item in self.processes:
            if item.process.poll() is not None:continue
            try:
                process=psutil.Process(item.process.pid)
                targets=[*process.children(recursive=True),process]
                for target in reversed(targets):
                    try:target.terminate()
                    except psutil.NoSuchProcess:pass
                _,alive=psutil.wait_procs(targets,timeout=5)
                for target in alive:
                    try:target.kill()
                    except psutil.NoSuchProcess:pass
                self.forced.append('OWNED_PROCESS_FALLBACK')
            except psutil.NoSuchProcess:pass
        for item in self.processes:
            try:item.process.wait(timeout=10)
            except subprocess.TimeoutExpired:raise ValueError('ACCEPTANCE_OWNED_PROCESS_STOP_PENDING')
            for thread in item.threads:thread.join(3)
        remaining=[process for process in self.owned_children.values() if process.is_running()]
        if remaining:
            self.forced.append('OWNED_DESCENDANT_FALLBACK')
            for process in remaining:
                try:process.terminate()
                except psutil.NoSuchProcess:pass
            _,alive=psutil.wait_procs(remaining,timeout=5)
            for process in alive:
                try:process.kill()
                except psutil.NoSuchProcess:pass
            _,alive=psutil.wait_procs(alive,timeout=5)
            if alive:raise ValueError('ACCEPTANCE_OWNED_DESCENDANT_STOP_PENDING')


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tools',type=Path,required=True,help='Existing verified native tool directory; never copied or installed.')
    parser.add_argument('--report',type=Path,required=True,help='New curated report outside scratch.')
    parser.add_argument('--duration-seconds',type=int,default=90,choices=range(90,181),metavar='90..180')
    args=parser.parse_args(argv)
    if not args.tools.is_absolute() or not args.tools.is_dir():parser.error('--tools must be an existing absolute directory')
    if not args.report.is_absolute() or not args.report.parent.is_dir() or args.report.exists():parser.error('--report must be new and in an existing absolute directory')
    started=time.monotonic();run=None;failure='';checks=[];source='SOURCE_EXPORT_NOT_COMPLETED';metrics={}
    with tempfile.TemporaryDirectory(prefix='gg-cli-native-acceptance-') as temporary:
        with ArtifactBudget(Path(temporary)) as budget:
            try:
                run=Acceptance(budget.path,args.tools,budget,args.duration_seconds);source=run.source_version
                run.prepare();run.cycle();run.reopen();run.cycle(restart=True);run.reopen()
            except Exception as error:
                failure=public_code(error)
            finally:
                if run is not None:
                    try:run.cleanup()
                    except Exception as error:failure=failure or public_code(error)
                    checks=run.checks
                    if run.forced:failure=failure or 'ACCEPTANCE_FORCED_PROCESS_CLEANUP'
                    metrics=dict(peak_sampled_bytes=run.peak_sampled_bytes,command_count=run.command_count,
                        cycles=run.cycles,elapsed_seconds=round(time.monotonic()-started,3),forced_process_cleanup=len(run.forced))
                    if failure:
                        metrics['last_foreground_summaries']=[item.metrics() for item in run.processes if item.summary is not None]
                        for index,row in enumerate(metrics['last_foreground_summaries']):
                            checks.append(dict(name=f'foreground_failure_summary_{index}',status='FAIL',detail=
                                f'role {row["node_role"]}; stage {row["operator_start"]}; ready {row["ready"]}; '+
                                f'connection {row["connection_state"]}; maximum certificate {row["maximum_height"]}; exit {row["returncode"]}; '+
                                f'last error {row["last_error"]}.'))
                    source=run.source_version
        # Budget context has checked and removed all private scratch before a
        # concise, non-secret report is retained outside it.
        if failure:checks.append(dict(name='acceptance',status='FAIL',detail=failure))
        checks.append(dict(name='signed_cli_payment',status='SKIP',detail='Not executed: live account review and signature require the same interactive CLI session. No API path substituted.'))
        checks.append(dict(name='sampled_resources',status='PASS',detail=f'Logical sampled scratch peak {metrics.get("peak_sampled_bytes",0)} bytes; elapsed {metrics.get("elapsed_seconds",0)} seconds; no tool binary/SDK copy.'))
        budget.write_report(args.report,purpose='Actual exported Windows CLI: four protected loopback validators, finite stop, cold restart, authenticated LIGHT proof.',
            run_command=subprocess.list2cmdline([sys.executable,'-X','utf8','-B',str(Path(__file__).absolute()),
                '--tools',str(args.tools),'--report',str(args.report),'--duration-seconds',str(args.duration_seconds)]),
            source_version=source,checks=checks,failures=[failure] if failure else [],
            limitations=['Windows local loopback only; no physical phone, Linux runtime, LAN/public network or throughput acceptance.',
                'Raw private profiles, node databases, observations and stdout were deleted; retained results are report-based.',
                'Storage numbers are periodic logical-byte samples and a final stopped budget check, not a continuous peak quota.'],
            recreate='Run the exact command with the installed verified core and a new report destination; all profiles are new temporary identities.')
    # Numeric/boolean metrics contain no signer material or profile paths.
    print(json.dumps(dict(status='FAIL' if failure else 'PASS',error=failure or None,**metrics),separators=(',',':')),flush=True)
    return 1 if failure else 0


if __name__=='__main__':raise SystemExit(main())
