"""Portable GG terminal UI, one-shot CLI and explicit owned foreground labs.

The terminal renders public service data and forwards explicit operations to
TerminalService. It never constructs a transaction or chooses an RPC endpoint.
"""
from __future__ import annotations

import argparse
import asyncio
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
import json
import math
import os
from pathlib import Path
import re
import shlex
import signal
import sys
import threading
import time
import unicodedata

from backend.terminal_menu import MESSAGES,certified_rule_label,mining_wait_rows,resource_rows
from backend.gg_protocol_diagnostics import failure as protocol_failure,remember_cleanup_error

VIEWS=('WALLET','MARKETPLACE','NETWORK')
PRODUCER_PALETTE=(0,2,1,4,5,3,6,7,8,9,10,11,12,13,14,15)
RESOURCE_LABELS=(('overall','Totalt'),('cpu','CPU'),('gpu','GPU'),('ram','Minne'),('network','Nätverk'))
FOREGROUND_COMMANDS=frozenset({'network.start','dag.live_start','lan.start','lan.join_file','lan.resume','protocol.run','protocol.connect','protocol.node_start','protocol.light_start','protocol.replica_restore_start','protocol.local_validator_start'})
OFFLINE_COMMAND_ERRORS = {
    'protocol.device_measure': 'GG_PROTOCOL_DEVICE_MEASURE_OFFLINE_REQUIRED',
    'protocol.recovery_review': 'GG_PROTOCOL_RECOVERY_REVIEW_OFFLINE_REQUIRED',
    'protocol.account_verify': 'GG_PROTOCOL_ACCOUNT_VERIFY_OFFLINE_REQUIRED',
    'protocol.receipt_verify': 'GG_PROTOCOL_RECEIPT_VERIFY_OFFLINE_REQUIRED',
}


def light_start_progress(step, *, waiting_for_relay=False):
    stage = ('Förbereder Light-profilen', 'Autentiserar reläet', 'Verifierar första certifikatet', 'Certifikat verifierat')[step]
    if step == 0 and waiting_for_relay:
        stage = 'Väntar på reläets anslutningskort'
    return f'[{"█" * step}{"░" * (3 - step)}] {step}/3 LIGHT · {stage}'


def _light_profile_status(settings_path):
    waiting=False
    if settings_path is not None:
        from backend.gg_protocol_setup import _path
        try:waiting=not _path(settings_path).is_file()
        except (OSError,ValueError):pass
    return light_start_progress(0,waiting_for_relay=waiting)


@contextmanager
def show_start_status(label):
    if label is None:
        yield (lambda _: None),nullcontext
        return
    import threading

    stopped = threading.Event()
    began = time.monotonic()
    stream = sys.stdout
    previous_width = 0
    lock = threading.Lock()
    paused = False

    def write_status():
        nonlocal previous_width
        try:
            columns = os.get_terminal_size(stream.fileno()).columns
        except (AttributeError, OSError, ValueError):
            columns = 80
        available = max(0, columns - 1)
        stage = label() if callable(label) else label
        elapsed = int(time.monotonic() - began)
        line = clip(f'{stage} · {elapsed} s', available)
        width = cell_width(line)
        stream.write('\r' + line + ' ' * max(0, min(previous_width, available) - width))
        stream.flush()
        previous_width = width

    def update():
        while not stopped.wait(1):
            with lock:
                if not paused:write_status()

    def set_label(value):
        nonlocal label
        with lock:
            label=value
            write_status()

    @contextmanager
    def pause():
        nonlocal paused,previous_width
        with lock:
            paused=True
            stream.write('\n')
            stream.flush()
            previous_width=0
        try:
            yield
        finally:
            with lock:
                paused=False
                write_status()

    write_status()
    worker = threading.Thread(target=update, name='GG terminal startup', daemon=True)
    worker.start()
    try:
        yield set_label,pause
    finally:
        stopped.set()
        worker.join()
        stream.write('\n')
        stream.flush()


SENSITIVE={'password','passphrase','mnemonic','words','answers','privatekey','private_key','secret','seed','seed_phrase',
           'validator_seed','node_seed','signing_key'}
_ESCAPE=re.compile(r'\x1b(?:\][^\x07\x1b]*(?:\x07|\x1b\\)|\[[0-?]*[ -/]*[@-~]|[PX^_][^\x1b]*(?:\x1b\\)|[@-_])')


def terminal_styles():
    """Use the same source palette as native GG controls, without importing Qt."""
    source = Path(__file__).resolve().parents[1] / 'config/gg-palette.json'
    palette = json.loads(source.read_text(encoding='utf-8'))
    roles = palette['roles']
    required = ('canvas', 'text', 'bright', 'accent', 'line', 'muted', 'selected',
                'positive', 'negative', 'warning', 'cyan', 'purple')
    if palette.get('schema') != 'gg.palette.v1' or any(
            not isinstance(roles.get(name), str) or not re.fullmatch(r'#[0-9a-f]{6}', roles[name])
            for name in required):
        raise ValueError('GG_TERMINAL_PALETTE_INVALID')
    return {'': 'bg:' + roles['canvas'] + ' ' + roles['text'],
            'title': roles['bright'] + ' bold', 'accent': roles['accent'] + ' bold',
            'rule': roles['line'], 'muted': roles['muted'],
            'section': roles['cyan'] + ' bold', 'trace': roles['positive'],
            **{f'wallet-meter-{index}': palette['colors'][slot] for index,slot in enumerate((4,0,5))},
            **{f'producer-{index}': palette['colors'][slot]+' bold' for index,slot in enumerate(PRODUCER_PALETTE)},
            'currentrow': 'bg:' + roles['selected'] + ' ' + roles['accent'] + ' noreverse',
            **{name: roles[name] for name in ('positive', 'negative', 'warning', 'cyan', 'purple')}}


def safe_text(value,limit=8192):
    """Remove terminal controls, OSC/CSI and bidi controls from untrusted data."""
    text=_ESCAPE.sub('',str(value if value is not None else '—')[:limit])
    return ''.join(c for c in text if unicodedata.category(c) not in {'Cc','Cf','Cs'} or c in '\n\t').replace('\t',' ')


def public_value(value,depth=0):
    if depth>16:return '[depth limit]'
    if isinstance(value,dict):
        return {safe_text(k,160):('[redacted]' if str(k).lower().replace('-','_') in SENSITIVE
                else public_value(v,depth+1)) for k,v in list(value.items())[:4096]}
    if isinstance(value,(list,tuple)):return [public_value(v,depth+1) for v in value[:4096]]
    if isinstance(value,str):return safe_text(value)
    if type(value) is float and not math.isfinite(value):return None
    if value is None or type(value) in {int,float,bool}:return value
    return safe_text(value)


def cell_width(text):
    return sum(0 if unicodedata.combining(c) else 2 if unicodedata.east_asian_width(c) in {'W','F'} else 1 for c in text)


def grouped_number(value):
    text = '—' if value is None else str(value)
    match = re.fullmatch(r'([+-]?)([0-9]+)(\.[0-9]+)?', text)
    if match is None:
        return text
    sign, digits, fraction = match.groups()
    first = len(digits) % 3
    groups = ([digits[:first]] if first else []) + [digits[i:i+3] for i in range(first, len(digits), 3)]
    return sign + ' '.join(groups) + (fraction or '')


def wallet_decimal(value):
    if not isinstance(value,(str,int,float)) or isinstance(value,bool):return None
    try:amount=Decimal(str(value))
    except InvalidOperation:return None
    return amount if amount.is_finite() and 0<=amount<Decimal('1e420') else None


def wallet_value(value):
    amount=wallet_decimal(value)
    return '—' if amount is None else '$'+grouped_number(f'{amount:.2f}')


def braille_plot(paths,columns,rows):
    dots=[[0]*columns for _ in range(rows)]
    bits=((1,8),(2,16),(4,32),(64,128))
    for points in paths:
        for (x,y),(end_x,end_y) in zip(points,points[1:]):
            dx,dy=end_x-x,end_y-y
            steps=max(abs(dx),abs(dy),1)
            for step in range(steps+1):
                px=x+round(dx*step/steps)
                py=y+round(dy*step/steps)
                dots[py//4][px//2]|=bits[py%4][px%2]
    return [''.join(chr(0x2800+cell) if cell else ' ' for cell in row).rstrip() for row in dots]


def wallet_price_line(prices,width):
    columns=min(width,32)
    samples=[price for price in prices[-2*columns:] if type(price) in (int,float) and 0<price<=1e100]
    if len(samples)<2:return []
    rows=3
    low=min(samples)
    price_range=max(samples)-low
    bottom=4*rows-1
    points=[
        (round(index*(2*columns-1)/(len(samples)-1)),
         bottom-round(bottom*(price-low)/price_range) if price_range else bottom//2)
        for index,price in enumerate(samples)
    ]
    return braille_plot((points,),columns,rows)


def wallet_value_arc(amount,width):
    columns=min(32,width)
    band_rows=4
    if cell_width(amount)>columns-2*band_rows-2:return []
    rows=2*band_rows
    outer_height=4*rows-1
    outer_radius=columns-0.5
    inner_height=outer_height-4*band_rows
    inner_radius=outer_radius-2*band_rows
    strokes=[]
    for x in range(2*columns):
        distance=abs(x-outer_radius)
        top=outer_height-round(outer_height*math.sqrt(1-(distance/outer_radius)**2))
        end=outer_height
        if distance<=inner_radius:
            end-=1+round(inner_height*math.sqrt(1-(distance/inner_radius)**2))
        strokes.append(((x,top),(x,end)))
    chart=braille_plot(strokes,columns,rows)
    start=(columns-cell_width(amount))//2
    chart[-1]=chart[-1][:start]+amount+chart[-1][start+cell_width(amount):]
    return [' '*((width-columns)//2)+line for line in chart]


def clip(value,width):
    text=safe_text(value).replace('\n',' ')
    if width<=0:return ''
    if cell_width(text)<=width:return text
    result='';remaining=max(0,width-1)
    for char in text:
        size=cell_width(char)
        if size>remaining:break
        result+=char;remaining-=size
    return result+'…'


def pad(value,width):
    text=clip(value,width)
    return text+' '*max(0,width-cell_width(text))


def pair(left,right,width):
    right=clip(right,max(0,width//2))
    return pad(left,max(0,width-cell_width(right)))+right


def terminal_panel(title, rows, width, height):
    if height < 3 or width < 8:
        return [pad(row, width) for row in rows[:height]]
    title = ' '+clip(title, width-6)+' '
    interior = width-4
    return ['╭─'+title+'─'*(width-3-cell_width(title))+'╮',
            *['│ '+pad(rows[index] if index<len(rows) else '',interior)+' │' for index in range(height-2)],
            '╰'+'─'*(width-2)+'╯']


def wrap(value,width):
    result=[]
    for paragraph in safe_text(value).splitlines() or ['']:
        line='';used=0
        for char in paragraph:
            size=cell_width(char)
            if used+size>width and line:result.append(line);line='';used=0
            line+=char;used+=size
        result.append(line)
    return result


def _secret_arguments(args):
    if isinstance(args,dict):
        return any(str(k).lower().replace('-','_') in SENSITIVE or _secret_arguments(v) for k,v in args.items())
    return isinstance(args,list) and any(_secret_arguments(v) for v in args)


def _argument_json(text):
    def pairs(rows):
        value={}
        for key,item in rows:
            if key in value:raise ValueError('TERMINAL_DUPLICATE_ARGUMENT')
            value[key]=item
        return value
    def constant(_):raise ValueError('TERMINAL_ARGUMENT_NONFINITE')
    def floating(raw):
        value=float(raw)
        if not math.isfinite(value):raise ValueError('TERMINAL_ARGUMENT_NONFINITE')
        return value
    return json.loads(text,object_pairs_hook=pairs,parse_constant=constant,parse_float=floating)


def _windows_public_path_guard(text):
    # Inspect lexical words before escape processing. Keys may themselves be
    # quoted ("pa"th=...) or share quotes with values ("path=..."). Keep the
    # original value's slashes so these spellings cannot retarget a UNC path.
    key=[];value=[];in_value=False;quote=None;position=0
    def check():
        name=''.join(key)
        if (name in {'path','testnet_root'} or name.endswith(('_path','_dir'))) and ''.join(value).startswith(('\\\\','//')):
            raise ValueError('TERMINAL_UNC_PATH_FORBIDDEN')
    while position<len(text):
        char=text[position];position+=1
        if char in {'\"',"'"} and quote in (None,char):
            quote=None if quote==char else char
        elif char=='\\' and quote!="'" and position<len(text):
            following=text[position];position+=1
            if in_value:value.extend((char,following))
            else:key.append(following)
        elif char.isspace() and quote is None:
            check();key=[];value=[];in_value=False
        elif char=='=' and not in_value:in_value=True
        else:(value if in_value else key).append(char)
    check()


def _command_words(text):
    # The outer Windows shell has already processed argv. Preserve bare drive
    # paths in our key=value language, while retaining POSIX quoting/escaping
    # for labels and for Unix terminals. Quoted paths already work in shlex.
    if os.name=='nt':
        _windows_public_path_guard(text)
        result=[];position=0;quote=None
        while position<len(text):
            if quote is None and (position==0 or text[position-1].isspace()):
                path=re.match(r'[a-z][a-z0-9_]*=[A-Za-z]:\\[^\s\'\"]*',text[position:])
                if path:
                    result.append(path.group().replace('\\','\\\\'));position+=len(path.group());continue
            char=text[position];result.append(char);position+=1
            if char=='\\' and quote!="'" and position<len(text):
                result.append(text[position]);position+=1
            elif char in {'\"',"'"}:
                if quote is None:quote=char
                elif quote==char:quote=None
        text=''.join(result)
    return shlex.split(text)


def parse_command(text,extra=None):
    text=text.strip().lstrip(':').strip()
    if not text:raise ValueError('TERMINAL_COMMAND_REQUIRED')
    command,_,tail=text.partition(' ')
    if not re.fullmatch(r'[a-z][a-z0-9_.]{0,63}',command):raise ValueError('TERMINAL_COMMAND_INVALID')
    args={}
    if tail.strip().startswith('{'):
        args=_argument_json(tail)
        if not isinstance(args,dict):raise ValueError('TERMINAL_ARGUMENT_OBJECT_REQUIRED')
    elif tail.strip():
        for token in _command_words(tail):
            key,separator,value=token.partition('=')
            if not separator or not re.fullmatch(r'[a-z][a-z0-9_]{0,63}',key) or key in args:
                raise ValueError('TERMINAL_ARGUMENT_INVALID')
            # Financial values remain exact strings, never binary floats.
            if key in {'sender','index','count','blocks','transactions_per_block','max_transactions_per_block','max_blocks_per_submission','interval_ms','producer_count','port','p2p_port','producer_slot','duration_ms','duration_seconds','batch','timeout',
                       'attempts','timeout_seconds','commission_bps','offset','limit','payment_index','expected_generation'} and re.fullmatch(r'-?\d+',value):args[key]=int(value)
            elif command=='protocol.node_cpu' and key=='percent' and re.fullmatch(r'\d{1,3}(?:\.\d{1,2})?',value):args[key]=float(value)
            elif key in {'auto_produce','distribute','allow_test_tokens','enable_test_tokens','allow_dag_transactions','enable_dag_transactions','enable_consensus','enable_segmented',
                         'consent','accept_operations','accept_accounts','auto_forward','produce_empty'} and value in {'true','false'}:args[key]=value=='true'
            else:args[key]=value
    if extra:
        for key,value in extra.items():
            if key in args:raise ValueError('TERMINAL_DUPLICATE_ARGUMENT')
            args[key]=value
    if _secret_arguments(args):raise ValueError('TERMINAL_SECRET_REQUIRES_INTERACTIVE_INPUT')
    return command,args


def _error(error):
    code=str(error)
    return code if re.fullmatch(r'[A-Z][A-Z0-9_]{1,95}',code) else 'TERMINAL_OPERATION_FAILED'


def _error_report(error):
    """Retain typed startup/cleanup causes without exception values or paths."""
    report={'status':'ERROR','error':_error(error)}
    causes=[]
    current=error
    seen=set()
    while current is not None and id(current) not in seen and len(causes)<8:
        seen.add(id(current))
        row={'type':type(current).__name__}
        value=str(current)
        if re.fullmatch(r'GG_[A-Z0-9_]{1,79}',value):row['code']=value
        for name in ('errno','winerror','sqlite_errorcode'):
            number=getattr(current,name,None)
            if type(number) is int:row[name]=number
        sqlite_name=getattr(current,'sqlite_errorname',None)
        if type(sqlite_name) is str and re.fullmatch(r'SQLITE_[A-Z0-9_]{1,64}',sqlite_name):
            row['sqlite_errorname']=sqlite_name
        causes.append(row)
        current=current.__cause__ or current.__context__
    if len(causes)>1 or report['error']=='TERMINAL_OPERATION_FAILED':report['causes']=causes
    cleanup=protocol_failure(error).get('cleanup')
    if cleanup:report['cleanup']=cleanup
    return report


def _object(value):return value if isinstance(value,dict) else {}


def _rate_deadline(metrics):
    value=metrics.get('valid_until_monotonic')
    return value if type(value) in (int,float) and 0<=value<math.inf else None


def _protocol_view(state):
    for value in (state.get('lan_dag'),state.get('parallel_dag'),state):
        body=_object(value);network=_object(body.get('protocol_network'))
        if network and (network.get('active') is True or network.get('source_profile')
                        or _object(network.get('operator_start')).get('state') not in (None,'NONE')):
            return body
    return {}


def _startup_failure(network):
    operator=_object(network.get('operator_start'))
    failed=operator.get('state')=='FAILED' and operator.get('pending') is False
    candidates=[operator.get('last_error')] if failed else []
    for field in ('recovery_startup','archive_startup'):
        progress=_object(network.get(field))
        code=progress.get('last_error')
        if progress.get('phase')=='FAILED' or progress.get('phase')=='UNAVAILABLE' and code:
            failed=True
            candidates.append(code)
    for code in candidates:
        if isinstance(code,str) and re.fullmatch(r'GG_[A-Z0-9_]{1,80}',code):return code
    return 'GG_PROTOCOL_OPERATOR_START_FAILED' if failed else ''


def _recovery_line(network):
    labels={'STARTING':'Förbereder nodstart', 'INVENTORY':'Kontrollerar lokala filer',
        'ARCHIVE_AUDIT':'Verifierar arkivets original', 'FULL_ORIGINAL_AUDIT':'Verifierar arkivets original',
        'ARCHIVE_RESTORE':'Återställer lokalt tillstånd', 'RESTORING_APPLICATION':'Återställer lokalt tillstånd',
        'APPLICATION_RESTORED':'Tillstånd återställt', 'VERIFY_HISTORY':'Verifierar historiken',
        'VERIFY_SDK_BINDINGS':'Verifierar SDK-tillståndet', 'SDK_START':'Startar noden',
        'STOP_PENDING':'Inväntar stoppad process', 'STOPPED':'Noden stoppad', 'UNAVAILABLE':'Startstatus saknas'}
    for field in ('recovery_startup','archive_startup'):
        progress=_object(network.get(field))
        phase=progress.get('phase')
        if type(phase) is not str or phase not in labels:continue
        for key,suffix in (('processed_height',' · höjd '),('verified_through',' · verifierat t.o.m. ')):
            height=progress.get(key)
            if type(height) is str and re.fullmatch(r'0|[1-9][0-9]{0,18}',height):
                return labels[phase]+suffix+grouped_number(height)
        return labels[phase]
    return ''


def _measured_recovery_step(protocol):
    network=_object(protocol.get('protocol_network'))
    progress=network.get('recovery_step_progress')
    if (progress is None or network.get('active') is not True or protocol.get('node_ready') is True
            or protocol.get('state') in ('FAULT','STOPPED') or _startup_failure(network)):return None
    from backend.gg_native_start import parse_recovery_step_progress
    phase=_object(network.get('recovery_startup')).get('phase')
    return parse_recovery_step_progress(progress,phase,published=True)


def _recovery_step_line(protocol,width):
    measurement=_measured_recovery_step(protocol)
    if measurement is None:return ''
    step,done,total=measurement
    labels={'ARCHIVE_SEGMENTS':('Verifierar arkivsegment','Arkivsegment'),
        'STORE_RECORDS':('Kontrollerar lokala poster','Lokala poster'),
        'CHECKPOINT_HEIGHTS':('Verifierar kontrollpunktens historik','Kontrollpunkt'),
        'HISTORY_REPLAY':('Spelar upp originalhistoriken','Originalhistorik'),
        'FLOOR_CATCHUP':('Verifierar fram till sparat certifikat','Sparat certifikat')}
    percent=f'{done*100//total} %'
    counted=f'{percent} · {grouped_number(done)}/{grouped_number(total)}'
    for label in labels[step]:
        cells=min(12,width-cell_width(f'{label} [] {counted}'))
        if cells>=4:
            filled=done*cells//total
            return f'{label} [{"█"*filled}{"░"*(cells-filled)}] {counted}'
    for label in labels[step]:
        compact=f'{label} · {counted}'
        if cell_width(compact)<=width:return compact
    if cell_width(counted)<=width:return counted
    return f'{labels[step][-1]} · {percent}'


def _protocol_display_address(row):
    # Derive the human alias from the canonical key rather than trusting a
    # potentially inconsistent display field in an observation.
    raw=row.get('address')
    try:
        from backend.gg_account_address import format_address
        return format_address(raw)
    except (ValueError,TypeError):
        return safe_text(raw if raw is not None else '—')


def selected_transfer_review(state,selection,network_view=False):
    """Keep the selected account's frozen draft and its exact send binding."""
    local=network_view or selection.get('scope')=='LOCAL_TEST' or str(selection.get('account_id','')).startswith('gg-test-')
    if local:return _object(_object(state.get('consensus')).get('review'))
    account=selection.get('account_id')
    drafts=_object(state.get('wallet')).get('transfers',[])
    if isinstance(drafts,dict):drafts=drafts.get('transfers',[])
    for draft in drafts:
        body=_object(draft.get('body'))
        if draft.get('state')=='PREPARED' and body and account and body.get('account_id')==account:
            return dict(body,id=draft.get('id'),review_digest=draft.get('review_digest'))
    return {}


def public_transfer_review(review):
    return {'Från':review.get('from',review.get('sender')),'Till':review.get('to',review.get('recipient')),
            'Belopp':str(review.get('amount','—'))+' '+str(review.get('symbol','')),
            'Nätverk':review.get('chain_id'),'Mint':review.get('mint') or review.get('symbol'),
            'Avgift och kontohyra SOL':review.get('cost_sol')}


def detail_lines(value,width,depth=0):
    """Small native text tree. No HTML, textures, overlays or escape markup."""
    lines=[]
    prefix=' '*min(depth*2,12)
    if isinstance(value,dict):
        for key,item in value.items():
            label=safe_text(key).replace('_',' ')
            if isinstance(item,(dict,list)):
                lines.append(clip(prefix+label.upper(),width))
                lines.extend(detail_lines(item,width,depth+1))
            else:lines.extend(wrap(prefix+label+': '+safe_text(item),width))
    elif isinstance(value,list):
        for index,item in enumerate(value):
            if isinstance(item,(dict,list)):
                lines.append(clip(prefix+'['+str(index+1)+']',width));lines.extend(detail_lines(item,width,depth+1))
            else:lines.extend(wrap(prefix+'- '+safe_text(item),width))
    else:lines.extend(wrap(prefix+safe_text(value),width))
    return lines


def device_measurement_details(facts):
    def metric(name, divisor, unit):
        value=facts.get(name)
        if type(value) not in (int,float) or not 0<=value<math.inf:
            return 'Ej tillgängligt'
        number=f'{value/divisor:.2f}'.rstrip('0').rstrip('.')
        return f'{number} {unit}'
    gpu=facts.get('gpu_compute_supported')
    return {'LOKAL ENHETSMÄTNING':{
        'CPU-stickprov':metric('cpu_checks_per_second',1,'kontroller/s'),
        'Minne totalt':metric('memory_total_bytes',1048576,'MiB'),
        'Minne tillgängligt':metric('memory_available_bytes',1048576,'MiB'),
        'Rapporterad länkhastighet':metric('network_link_bytes_per_second',125000,'Mbit/s'),
        'GPU-stöd för nodarbete':'Ja' if gpu is True else 'Inaktivt' if gpu is False else 'Ej tillgängligt'}}


@dataclass(frozen=True)
class ResourceField:
    name:str
    label:str
    percent:float|None
    editable:bool=True
    relative:float|None=None
    maximum:float=100
    revision:int|None=None
    epoch:int|str|None=None
    automatic:bool|None=None


@dataclass
class TerminalModel:
    state:dict=field(default_factory=dict)
    view:int=0
    selected:int=0
    query:str=''
    details:bool=False
    detail_offset:int=0
    notice:str='Läser lokal status…'
    busy:bool=False
    result:object=None
    result_details:bool=False
    public_market:bool=False
    resource_index:int|None=None

    def protocol(self):return _protocol_view(self.state)

    def resource_fields(self):
        lan=_object(self.state.get('lan_dag'))
        info=_object(lan.get('dag_resources'))
        budget=_object(info.get('budget'))
        if (_object(lan.get('lan_setup')).get('active') is True
                and _object(lan.get('observation')).get('read_only') is not True and budget):
            hardware=_object(info.get('hardware'))
            plan=_object(_object(info.get('plan')).get('resources'))
            return 'lan.resources', [ResourceField(name,label,budget[name],
                name!='gpu' or hardware.get('gpu_compute_supported') is True,
                _object(plan.get(name)).get('relative_percent'))
                for name,label in RESOURCE_LABELS
                if type(budget.get(name)) in (int,float) and 0<=budget[name]<=100]
        protocol=self.protocol()
        network=_object(protocol.get('protocol_network'))
        active=network.get('active') is True
        if active and _object(protocol.get('observation')).get('read_only') is True:
            return '', []
        resources=_object(network.get('resources')) if active else {}
        kernel=_object(resources.get('kernel'))
        group=_object(kernel.get('group'))
        percent=group.get('cpu_rate_percent')
        verified_cpu=(kernel.get('verified') is True and group.get('verified') is True
                and group.get('provider')=='WINDOWS_JOB_OBJECT' and group.get('cpu_rate_scope')=='THIS_OWNED_NODE_NATIVE_SDK_CHILDREN'
                and type(percent) in (int,float) and 0<percent<=100)
        enclosing=group.get('enclosing_cpu_rate_percent')
        enclosing_field=[ResourceField('enclosing','CPU · yttre grupp',enclosing,False)] if (
            verified_cpu and type(enclosing) in (int,float) and 0<enclosing<100) else []
        work=_object(resources.get('work_budget') if active else self.state.get('device_work_budget'))
        if work:
            budget=_object(work.get('budget'))
            effective=_object(work.get('effective'))
            supported=_object(work.get('supported'))
            revision,epoch=work.get('revision'),work.get('epoch')
            if type(revision) is not int or revision<0 or type(epoch) not in (int,str):
                return '', []
            fields=[]
            for name,label in RESOURCE_LABELS:
                selected=budget.get(name)
                if type(selected) not in (int,float) or not 0<=selected<=100:
                    continue
                actual=effective.get(name)
                if type(actual) not in (int,float) or not 0<=actual<=100:
                    actual=None
                if name=='overall' and work.get('activity')=='IDLE':
                    label+=' · vila'
                fields.append(ResourceField(name,label,selected,supported.get(name) is True,actual,
                                            revision=revision,epoch=epoch))
            automatic=work.get('automatic')
            if type(automatic) is bool:
                fields.append(ResourceField('automatic','Automatiskt',None,revision=revision,epoch=epoch,
                                            automatic=automatic))
            return 'protocol.node_resources', fields+enclosing_field
        if verified_cpu:
            basis_points=_object(resources.get('requested')).get('owner_cpu_basis_points')
            ceiling=basis_points/100 if type(basis_points) is int and 0<basis_points<=10000 else 100
            fields=[ResourceField('cpu','CPU · SDK',percent,maximum=ceiling)]
            return 'protocol.node_cpu', fields+enclosing_field
        return '', []

    def rows(self):
        if self.view==0:
            wallet=_object(self.state.get('wallet'))
            rows=wallet.get('positions',wallet.get('rows',[])) or []
        elif self.view==1:
            market=_object(self.state.get('marketplace'))
            rows=(_object(market.get('public_catalog')).get('rows',[]) if self.public_market else market.get('listings',[])) or []
        else:rows=(self.protocol().get('own_financial_accounts',[]) if self.protocol()
                   else _object(self.state.get('consensus')).get('accounts',[])) or []
        query=self.query.casefold()
        return [row for row in rows if isinstance(row,dict) and (not query or query in safe_text(json.dumps(public_value(row),ensure_ascii=False)).casefold())]

    def selection(self):
        rows=self.rows()
        self.selected=min(max(0,self.selected),max(0,len(rows)-1))
        return rows[self.selected] if rows else {}

    def detail(self):
        if self.result_details:return self.result or {}
        selected=self.selection()
        if self.view==2:
            protocol=self.protocol()
            if protocol:
                return {'KONTO':selected,'DAGoblin':foreground_summary('protocol.run',protocol),
                        'KOMMANDON':'Använd : protocol.account_review, protocol.account_sign och protocol.submit_account för uttryckliga kontoåtgärder.'}
            network=_object(self.state.get('consensus'))
            review=network.get('review')
            if review:return {'GRANSKA TESTÖVERFÖRING':public_transfer_review(review),'NÄTVERK':{k:network.get(k) for k in ('state','chain_id','height','state_height','online','quorum_required','operator_count','physical_hosts')}}
            return {'KONTO':selected,'NÄTVERK':{k:network.get(k) for k in ('state','chain_id','height','state_height','online','quorum_required','operator_count','physical_hosts','benchmark','last_test','validators')},'HÄNDELSER':network.get('events',[])[-6:]}
        if self.view==1:
            market=_object(self.state.get('marketplace'))
            return {'SAMLINGSPASS' if self.public_market else 'OBJEKTPASS':selected,'KÄLLA':'Publik katalog · ingen säljorder' if self.public_market else 'Lokalt dokumenterat'}
        return {}

    def wallet_overview(self,width,*,show_address=False):
        selected=self.selection()
        if not selected:return ['Välj en tillgång för att se saldot.']
        symbol=selected.get('symbol','?')
        network=selected.get('network','')
        name=selected.get('name')
        lines=[clip(f'{symbol} · {network}' if network else symbol,width)]
        if name and name not in (symbol,network):lines.extend(wrap(name,width))
        certificate=selected.get('certificate_height')
        balance_state=selected.get('balance_state')
        if balance_state=='VERIFIED_READ':
            balance_label='SENAST VERIFIERAT SALDO' if selected.get('balance_current') is False else 'VERIFIERAT SALDO'
        else:
            balance_label='SALDO'
        quantity=grouped_number(selected.get('quantity'))
        lines.extend(['',balance_label,*wrap(f'{quantity} {symbol}' if quantity!='—' else quantity,width)])
        value=selected.get('value_usd')
        if value is not None:lines.append(clip(wallet_value(value),width))
        account=selected.get('label') or selected.get('profile')
        if account:lines.extend(['','KONTO',*wrap(account,width)])
        if certificate is not None:lines.append(clip('Certifikat '+grouped_number(certificate),width))
        address=selected.get('address')
        if show_address and address:
            lines.extend(['','TA EMOT',*wrap(address,width)])
        prices=_object(selected.get('sparkline')).get('prices')
        if isinstance(prices,list):
            chart=wallet_price_line(prices,width)
            if chart:
                title='PRISHISTORIK' if selected.get('price_state')=='CURRENT' else 'PRISHISTORIK · SPARAD'
                lines.extend(['',title,*chart])
        activity=self.wallet_activity(selected)
        if activity:
            lines.extend(['','SENASTE AKTIVITET',*(clip(message,width) for _,message in activity)])
        return lines

    def wallet_activity(self,selected):
        wallet=_object(self.state.get('wallet'))
        account=selected.get('account_id')
        asset=selected.get('asset_id')
        if not account or not asset:return []
        rows=[]
        if selected.get('symbol')=='GG-TEST':
            for event in wallet.get('events',[]):
                if event.get('account_id')==account and event.get('kind')=='UTDELNING':
                    rows.append((event.get('ts') or 0,'Utdelning '+str(event.get('message',''))))
        statuses={'FINALIZED':'Finaliserad','CONFIRMED':'Bekräftad','SUBMITTED':'Inskickad','UNCERTAIN':'Status okänd'}
        for transfer in wallet.get('transfers',[]):
            body=_object(transfer.get('body'))
            status=statuses.get(transfer.get('state'))
            if status and body.get('account_id')==account and body.get('asset_id')==asset:
                amount=grouped_number(body.get('amount'))
                rows.append((transfer.get('updated_at') or 0,f'{status} · {amount} {selected.get("symbol","?")}'))
        return sorted(rows,key=lambda row:row[0],reverse=True)[:3]

    def wallet_meter(self,width):
        wallet=_object(self.state.get('wallet'))
        balances={}
        for row in wallet.get('positions',wallet.get('rows',[])) or []:
            if not isinstance(row,dict):continue
            identity=row.get('asset_id') or row.get('id')
            amount=wallet_decimal(row.get('value_usd'))
            if identity and amount:
                label,previous=balances.get(identity,(row.get('symbol','?'),0))
                balances[identity]=(label,previous+amount)
        amounts=sorted(balances.values(),key=lambda entry:entry[1],reverse=True)
        if not amounts:return ['┄'*min(32,width)]
        if len(amounts)>3:
            amounts=amounts[:2]+[('Övriga',sum(amount for _,amount in amounts[2:]))]
        total=sum(amount for _,amount in amounts)
        extra=min(width,32)-2*len(amounts)+1
        lengths=[];labels=[];cumulative=0;used=0
        for symbol,amount in amounts:
            cumulative+=amount
            end=round(extra*cumulative/total)
            lengths.append('▰'*(1+end-used))
            used=end
            percent=round(100*amount/total)
            labels.append(f'{symbol} {percent} %' if percent else f'{symbol} <1 %')
        return [' '.join(lengths),clip('  ·  '.join(labels),width)]

    def heading(self,width,*,show_wallet_meter=False,show_wallet_arc=False):
        if self.view==0:
            summary=_object(_object(self.state.get('wallet')).get('summary'))
            value=wallet_value(summary.get('known_value_usd'))
            accounts=summary.get('account_count',0)
            unpriced=summary.get('unpriced_count',0)
            total='VÄRDERING SAKNAS' if value=='—' else 'VÄRDERAD DEL' if unpriced else 'TOTALVÄRDE'
            status=f'{accounts} '+('konto' if accounts==1 else 'konton')+f' · {summary.get("network_count",0)} nätverk'
            if unpriced:status+=f' · {unpriced} utan pris'
            meter=self.wallet_meter(width) if show_wallet_meter else []
            arc=wallet_value_arc(value,width) if show_wallet_arc else []
            if arc:
                meter=[' '*((width-cell_width(line))//2)+line for line in meter]
                return [total,*arc,*meter,clip(status,width)]
            return [pair(total,value,width),*meter,clip(status,width)]
        if self.view==1:
            market=_object(self.state.get('marketplace'))
            return [pair('MARKETPLACE',str(len(self.rows()))+' poster',width),clip('Publika samlingar · katalog, ej säljorder' if self.public_market else 'Lokala objekt · l byter till publik katalog',width)]
        protocol=self.protocol()
        if protocol:
            network=_object(protocol.get('protocol_network'));startup=_object(network.get('operator_start'))
            failed=_startup_failure(network)
            state=protocol.get('state','STOPPED')
            version=certified_rule_label(network)
            engine='DAGoblin '+version if version else 'DAGoblin'
            lines=[pair(engine+' · '+str(network.get('node_role') or 'profil'),'STARTFEL' if failed else state,width),
                    clip('Kontakt '+str(_object(protocol.get('lan')).get('connection_state','UNOBSERVED'))+' · certifikat '+grouped_number(protocol.get('certificate_height') or '—'),width),
                    clip('Betalningar '+grouped_number(protocol.get('certified_transactions'))+' · start '+str(startup.get('state','NONE')),width),
                    clip('TESTNET · : kommandon · x stoppar denna nod',width)]
            height=network.get('sync_height')
            syncing=state=='SYNCING' and _object(protocol.get('observation')).get('stale') is not True
            sync_line=''
            if syncing and type(height) is str and re.fullmatch(r'0|[1-9][0-9]{0,18}',height) and int(height)<=2**63-1:
                sync_line='Synkar · lokal SDK-höjd '+grouped_number(height)
            progress=failed or sync_line or _recovery_step_line(protocol,width) or _recovery_line(network)
            if progress:lines.insert(1,clip(progress,width))
            elif (network.get('node_role')=='LIGHT' and network.get('active') is True and protocol.get('node_ready') is not True
                    and startup.get('state')!='FAILED' and protocol.get('state') not in ('FAULT','STOPPED')):
                lines.insert(1,clip(light_start_progress(2),width))
            elif protocol.get('node_ready') is True:
                prefix='Arbete · ' if network.get('worker_active') is True else 'Senast · '
                lines[-1:-1]=[clip(prefix+row,width) for row in mining_wait_rows(network)]
                if startup.get('state')=='WAITING_FOR_WALLET':
                    lines.insert(-1,clip('Mining inväntar walletens verifierade kontobevis.',width))
                elif startup.get('state')=='NODE_STARTED' and startup.get('last_error'):
                    error=startup['last_error']
                    lines.insert(-1,clip(MESSAGES.get(error,'Miningstarten avbröts · '+str(error)),width))
            return lines
        network=_object(self.state.get('consensus'))
        online=network.get('online',0)
        if type(online) is not int:online=0
        lines=[pair('GG NÄTVERK',network.get('state','STOPPED'),width),
                clip('['+'#'*max(0,min(4,online))+'-'*(4-max(0,min(4,online)))+'] '+str(online)+'/4 validatorer · 3 krävs',width),
                clip('Certifierat block '+grouped_number(network.get('height') or '—')+' · tillstånd '+grouped_number(network.get('state_height')),width),
                clip(str(network.get('operator_count',1))+' operatör · '+str(network.get('physical_hosts',1))+' maskin · lokalt test',width)]
        benchmark=_object(network.get('benchmark'))
        if benchmark:lines.append(clip(str(benchmark.get('state',''))+' · '+grouped_number(benchmark.get('tps'))+' verifierade tx/s · p95 '+grouped_number(benchmark.get('p95_ms'))+' ms',width))
        samples=[v.get('elapsed_ms') for v in network.get('measurements',[]) if isinstance(v,dict) and type(v.get('elapsed_ms')) in {int,float} and math.isfinite(v['elapsed_ms']) and v['elapsed_ms']>=0][-min(40,width-4):]
        if samples:
            maximum=max(samples) or 1
            lines.append(clip('ms '+''.join(' .:-=+*#'[min(7,int(v/maximum*7))] for v in samples)+' '+str(max(samples)),width))
        return lines

    def row_lines(self,row,index,width):
        marker='> ' if index==self.selected else '  '
        available=max(0,width-2)
        if self.view==0:
            symbol=str(row.get('symbol','?'))
            network=str(row.get('network',''))
            quantity=grouped_number(row.get('quantity'))
            value=row.get('value_usd')
            if available>=39 and cell_width(quantity)<=available//2:
                first=pair(symbol,quantity,available)
                second=pair(network,wallet_value(value) if value is not None else '',available)
            else:
                first=clip(f'{symbol} · {network}' if network else symbol,available)
                second=quantity
        elif self.view==1:
            first=pair(row.get('title',row.get('name','Namnlöst')),row.get('price_label',row.get('status','')),available)
            second=(str(row.get('chain_id',''))+' · publik samling') if self.public_market else str(row.get('category',''))+' · '+str(row.get('material',row.get('source','Lokalt')))
        else:
            if self.protocol():
                first=pair(str(row.get('profile','Konto')),grouped_number(row.get('balance_atomic'))+' atomärt',available)
                return [marker+first,'  '+clip(_protocol_display_address(row),available)]
            account_index=row.get('index',index)
            if type(account_index) is not int:account_index=index
            first=pair('Konto '+str(account_index+1),grouped_number(row.get('quantity'))+' GG-NET-TEST',available)
            second=str(row.get('address','—'))
        return [marker+first,'  '+clip(second,available)]

    def payment_ticker(self,width,room,graph,blocks):
        protocol=self.protocol()
        live=protocol.get('node_ready') is True and graph.get('stale') is False
        rows=[]
        peak=max((row['transaction_count'] for row in blocks
                  if type(row.get('transaction_count')) is int and row['transaction_count']>0),default=1)
        for row in reversed(blocks[-(room-1):]):
            label=self.block_marker(row)
            count=row.get('transaction_count')
            if width>=33 and type(count) is int and count>0:
                label+=' '+'█'*max(1,(min(12,width//5)*count+peak-1)//peak)
            if width>=42:
                label+=' · cert '+grouped_number(row.get('certificate_height'))
            rows.append(pair(label,grouped_number(row.get('applied'))+' utförda',width))
        heading='BETALNINGSBLOCK'+(' · LIVE' if live else ' · HISTORIK' if rows else '')
        return [clip(heading,width),*(rows or [clip('Inväntar verifierade block',width)])]

    @staticmethod
    def block_marker(row):
        index=row.get('proposer_index')
        node='0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ'[index] if type(index) is int and 0<=index<36 else '?'
        return f"●{node} #{grouped_number(row.get('canonical_index'))}"

    @staticmethod
    def certified_blocks(graph):
        if graph.get('topology')!='SDK_CERTIFIED_DAG_SUMMARY_WINDOW':
            return []
        return [row for row in (graph.get('blocks') or [])[-128:] if isinstance(row,dict)
                and row.get('canonical_membership_verified') is True and row.get('state')=='SDK_CERTIFIED']

    def block_log(self,width,room):
        blocks=self.certified_blocks(_object(self.protocol().get('block_graph')))
        if not blocks:
            return ['Inväntar verifierade block']
        rows=[pair('CERTIFIKAT / NOD / BLOCK','BETALNINGSUTFALL',width)]
        for row in reversed(blocks[-max(1,room-1):]):
            left=f"{grouped_number(row.get('certificate_height')):>7}  {self.block_marker(row)}"
            rejected=row.get('rejected')
            outcome=f"+{grouped_number(row.get('applied'))} utförda"
            if rejected not in (None,0,'0'):
                outcome+=f"  −{grouped_number(rejected)} avvisade"
            rows.append(pair(left,outcome,width))
        return rows

    def network_monitor(self,width,room):
        protocol=self.protocol()
        graph=_object(protocol.get('block_graph'))
        metrics=_object(graph.get('metrics'))
        rates=[]
        deadline=_rate_deadline(metrics)
        if (protocol.get('node_ready') is True and graph.get('stale') is False
                and (deadline is None or time.monotonic()<deadline)
                and metrics.get('rate_basis')=='SDK_CERTIFIED_COUNTER_DELTAS_LOCAL_MONOTONIC_OBSERVATION'):
            for key,label in (('bps','Block/s'),('tps','Utförda tx/s')):
                value=metrics.get(key)
                if type(value) in (int,float) and 0<=value<math.inf:
                    rates.append(pair(label,grouped_number(f'{value:.2f}'),width))
        network=_object(protocol.get('protocol_network'))
        limits=[pair(name,value,width) for name,value in resource_rows(network.get('resources'))]
        gpu=_object(network.get('gpu_work'))
        if (gpu.get('basis')=='OWNED_OPENCL_QUEUE_EVENTS'
                and _object(protocol.get('observation')).get('stale') is not True):
            percent=gpu.get('queue_kernel_percent')
            if type(percent) in (int,float) and 0<=percent<=100:
                usage='<0,01 %' if 0<percent<.01 else f'{percent:.2f} %'.replace('.',',')
                kernel_ns=gpu.get('kernel_ns')
                if type(kernel_ns) is int and kernel_ns>0:
                    if kernel_ns<1000:duration=f'{kernel_ns} ns'
                    elif kernel_ns<1_000_000:duration=f'{kernel_ns/1000:.1f} µs'
                    else:duration=f'{kernel_ns/1_000_000:.2f} ms'
                    limits.append(pair('GPU-kö '+usage,duration.replace('.',','),width))
                else:
                    limits.append(pair('GPU-kö · kerneltid',usage,width))
            for label,sample in (('CPU · hash/s',_object(gpu.get('cpu'))),('GPU · hash/s',gpu)):
                value=sample.get('hashes_per_second')
                if type(value) is int and value>=0:limits.append(pair(label,grouped_number(value),width))
        blocks=self.certified_blocks(graph)
        ticker=self.payment_ticker(width,min(5,max(2,room-len(rates)-len(limits)-3)),graph,blocks)
        by_hash={row['hash']:row for row in blocks if isinstance(row.get('hash'),str)}
        links=[]
        for block in reversed(blocks[-4:]):
            if block.get('sdk_admission_verified') is not True:
                continue
            for parent_hash in (block.get('parent_hashes') or [])[:7]:
                parent=by_hash.get(parent_hash) if isinstance(parent_hash,str) else None
                if parent is not None:
                    links.append(clip(self.block_marker(parent)+' → '+self.block_marker(block),width))
        link_room=max(0,min(4,room-len(ticker)-len(rates)-len(limits)-3))
        current_limits=network.get('active') is True and _object(protocol.get('observation')).get('stale') is not True
        limit_title='RESURSGRÄNSER' if current_limits else 'SPARADE RESURSGRÄNSER'
        return [*ticker,*(['','FÖRÄLDRALÄNKAR',*links[:link_room]] if links and link_room else []),
                *(['',*rates] if rates else []),*(['',limit_title,*limits] if limits else [])][:room]

    def frame(self,width=80,height=24):
        width=max(24,min(300,width));height=max(8,min(120,height))
        rows=self.rows();self.selection()
        tab='  '.join(('['+name+']') if index==self.view else name for index,name in enumerate(('WALLET','MP','NÄTVERK')))
        title=pair('GG AI DESKTOP', 'GG-CLI',width)
        lines=[title,clip(tab,width),'']
        notice=self.notice
        room=max(1,height-6)
        if self.view==2 and self.resource_index is not None:
            command, fields=self.resource_fields()
            prestart=command=='protocol.node_resources' and _object(self.protocol().get('protocol_network')).get('active') is not True
            title=('RESURSER · FÖRE NODSTART' if prestart else 'RESURSER · LOKALT NODARBETE'
                   if command=='protocol.node_resources' else 'RESURSER · LOKAL LAN-NOD'
                   if command=='lan.resources' else 'RESURSER · EGEN NOD')
            content=[]
            for index,setting in enumerate(fields):
                label=setting.label
                if setting.automatic is not None:
                    detail='På' if setting.automatic else 'Av'
                else:
                    detail=f'{setting.percent:g} %'
                if index==self.resource_index:detail=f'[{detail}]'
                if command=='protocol.node_resources' and setting.name=='gpu' and not setting.editable:
                    label+=' · inaktiv'
                elif not setting.editable:
                    detail+=' · fast tak' if setting.name=='enclosing' else ' · används ej'
                elif command=='protocol.node_resources' and not prestart and setting.automatic is None:
                    if setting.relative is None:
                        label+=' · Inv. mätning'
                    else:
                        detail+=f' → {setting.relative:g} %'
                elif setting.relative is not None:
                    detail+=f' · behov {setting.relative:.1f} %'
                content.append(pair(label,detail,width-4))
            if not content:content=['Ingen redigerbar nod är aktiv']
            offset=max(0,(self.resource_index or 0)-max(1,room-2)+1)
            lines.extend(terminal_panel(title,content[offset:],width,room))
        elif self.details:
            detail=(self.wallet_overview(width,show_address=True) if self.view==0 and not self.result_details
                    else detail_lines(public_value(self.detail()),width))
            self.detail_offset=min(max(0,self.detail_offset),max(0,len(detail)-room))
            lines.extend(detail[self.detail_offset:self.detail_offset+room])
        else:
            wide=width>=105 and room>=3
            side_width=max(34,width//3) if wide else width
            panel_width=width-side_width-1 if wide else width
            left_width=panel_width-4 if room>=3 else panel_width
            show_monitor=self.view==2 and bool(self.protocol())
            monitor_height=min(8,max(4,room-7)) if show_monitor and not wide and room>=8 else 0
            log_height=min(12,max(6,room//3)) if show_monitor and wide and room>=17 else 0
            content_room=room-monitor_height-log_height
            panel_title=('TILLGÅNGAR','KATALOG','NOD OCH KONTON')[self.view]
            heading=self.heading(left_width,show_wallet_meter=left_width>=32 and content_room>=16,
                                 show_wallet_arc=wide and bool(rows) and content_room>=22)
            if show_monitor and content_room==3 and len(heading)>4 and not self.busy:
                notice=heading[1]
            content=heading+['']
            if self.query:content.append(clip('Sök: '+self.query,left_width))
            if self.view==0 and left_width>=41 and rows and content_room>=9:
                content.append('  '+pair('TILLGÅNG','SALDO',left_width-2))
            rows_room=max(1,(content_room-2-len(content))//2)
            first=max(0,min(self.selected-rows_room+1,max(0,len(rows)-rows_room)))
            for index in range(first,min(len(rows),first+rows_room)):
                content.extend(self.row_lines(rows[index],index,left_width))
            if not rows:
                protocol_view=self.protocol() if self.view==2 else None
                if protocol_view:
                    wallet=_object(_object(protocol_view.get('protocol_network')).get('local_validator_wallet'))
                    message={'VERIFYING':'Verifierar walletens lokala journal',
                        'VERIFIED':'Väntar på certifierat kontobevis',
                        'UNAVAILABLE':'Den länkade walleten kunde inte verifieras'}.get(wallet.get('state'),'Inga kontobevis ännu · : kommandon')
                    replay=_object(wallet.get('original_replay'))
                    percent=replay.get('percent')
                    if wallet.get('state')=='VERIFYING' and type(percent) is int and 0<=percent<=100:
                        message=f"Verifierar wallet · {percent} % · {grouped_number(replay.get('done'))}/{grouped_number(replay.get('total'))} buntar"
                        payments=_object(replay.get('payments'))
                        rate=payments.get('percent')
                        if type(rate) is int and 0<=rate<=100:
                            message=(f"Verifierar betalningar · {rate} % · {grouped_number(payments.get('done'))}/"
                                     f"{grouped_number(payments.get('total'))} · bunt "
                                     f"{grouped_number(payments.get('batch'))}/{grouped_number(replay.get('total'))}")
                else:message='Inga poster. a: lägg till · ?: hjälp'
                content.append(clip(message,left_width))
            panel=terminal_panel(panel_title,content,panel_width,content_room)
            if log_height:
                panel+=terminal_panel('BLOCKLOGG',self.block_log(left_width,log_height-2),panel_width,log_height)
            if wide:
                if show_monitor:details=self.network_monitor(side_width-4,room-2)
                elif self.view==0:details=self.wallet_overview(side_width-4)
                else:details=detail_lines(public_value(self.detail()),side_width-4)
                side=terminal_panel('NODMONITOR' if show_monitor else 'ÖVERSIKT',details,side_width,room)
                lines.extend(left+' '+right for left,right in zip(panel,side))
            else:
                lines.extend(panel)
                if monitor_height:
                    lines.extend(terminal_panel('NODMONITOR',self.network_monitor(width-4,monitor_height-2),width,monitor_height))
        while len(lines)<height-3:lines.append('')
        keys='1–3 flik  ↑↓ välj  / sök  ? hjälp  q ut'
        if width>=60:
            keys='1–3 flik  ↑↓ välj  Enter detaljer  / sök  : kommando  ? hjälp  q avsluta' if width>=76 else '1–3 flik  ↑↓ välj  / sök  : kommando  ? hjälp  q avsluta'
        if self.view==0:
            if self.details:keys='↑↓ rulla  Enter / Esc tillbaka  q avsluta'
            elif width>=63:keys='1–3 flik  ↑↓ välj  Enter detaljer  e ta emot  / sök  ? hjälp  q avsluta'
        if self.view==2 and self.resource_index is not None:
            selected=fields[self.resource_index] if self.resource_index<len(fields) else None
            if selected is not None and selected.automatic is not None:
                keys='↑↓ / Tab välj  Enter växlar  Esc tillbaka' if width>=50 else '↑↓ Tab  Enter växla  Esc'
            else:
                keys='↑↓ / Tab välj  Enter 1–100 %  +/-  Esc tillbaka' if width>=50 else '↑↓ Tab  Enter 1–100  Esc'
            if command=='protocol.node_resources':
                keys='m mät enhet  '+keys if width>=59 else 'm mät  ↑↓ Tab  Enter Esc'
        elif self.view==2 and self.resource_fields()[1]:
            keys='c resurser  '+keys
        lines.extend(['─'*width,clip(('ARBETAR · ' if self.busy else '')+notice,width),
                      clip(keys,width)])
        return [clip(line,width) for line in lines[:height]]


class TerminalApp:
    def __init__(self,service,*,input=None,output=None,color='always'):
        # Only fullscreen operation needs this optional terminal dependency.
        from prompt_toolkit.application import Application
        from prompt_toolkit.buffer import Buffer
        from prompt_toolkit.filters import Condition
        from prompt_toolkit.history import DummyHistory
        from prompt_toolkit.key_binding import KeyBindings
        from prompt_toolkit.layout import ConditionalContainer,HSplit,Layout,Window
        from prompt_toolkit.layout.controls import BufferControl,FormattedTextControl
        from prompt_toolkit.output import ColorDepth
        from prompt_toolkit.styles import Style
        self.service=service;self.model=TerminalModel();self.mode='';self._task=None;self._closing=False
        self._startup_error=''
        self._rate_expiry_timer=None
        self._form_active=False;self._form_task=None;self._loop=None;self._resource_edit=None
        self._private_application=None;self._interactive_prompt=None
        # Dispatch runs on one worker; only the UI loop owns terminal input.
        self.service.confirm=self._confirm_from_worker
        self.service.secret=self._secret_from_worker
        self.service.show_words=self._words_from_worker
        self.render_count=0
        self.command_buffer=Buffer(history=DummyHistory(),multiline=False,accept_handler=self._accept)
        self.body_control=FormattedTextControl(self._fragments,focusable=True)
        self.body_window=Window(self.body_control,always_hide_cursor=True,wrap_lines=False)
        self.editor=Window(BufferControl(self.command_buffer),height=1)
        layout=Layout(HSplit([self.body_window,ConditionalContainer(self.editor,Condition(lambda:bool(self.mode)))]),focused_element=self.body_window)
        keys=KeyBindings();normal=Condition(lambda:not self.mode)
        for key,view in [('1',0),('2',1),('3',2)]:
            def change(event,view=view):self._view(view)
            keys.add(key,filter=normal)(change)
        for key,delta in [('right',1),('left',-1),('tab',1),('s-tab',-1)]:
            def change(event,key=key,delta=delta):
                index=self.model.resource_index
                if key in ('tab','s-tab') and index is not None:
                    count=len(self.model.resource_fields()[1])
                    if count:self.model.resource_index=(index+delta)%count
                    self.application.invalidate()
                else:self._view((self.model.view+delta)%3)
            keys.add(key,filter=normal)(change)
        for key,delta in [('down',1),('up',-1),('pagedown',8),('pageup',-8)]:
            def move(event,delta=delta):
                if self.model.resource_index is not None:
                    fields=self.model.resource_fields()[1]
                    self.model.resource_index=max(0,min(len(fields)-1,self.model.resource_index+delta))
                elif self.model.details:self.model.detail_offset=max(0,self.model.detail_offset+delta)
                else:self.model.selected=max(0,min(max(0,len(self.model.rows())-1),self.model.selected+delta))
                self.application.invalidate()
            keys.add(key,filter=normal)(move)
        @keys.add('enter',filter=normal)
        def details(event):
            if self.model.resource_index is not None:
                choice=self._selected_resource()
                if choice is not None:
                    _,setting=choice
                    if setting.automatic is not None:
                        self._apply_resource(choice)
                        return
                    self._edit('resource')
                    if choice[0]=='protocol.node_resources':self._resource_edit=choice
                    self.model.notice=f'{setting.label} · {setting.percent:g} % · skriv nytt värde och tryck Enter'
                return
            if self.model.view==1 and not self.model.details and self.model.selection().get('id'):
                if self.model.public_market:self.submit('marketplace.public',{'operation':{'action':'select','id':self.model.selection()['id']}})
                else:self.submit('marketplace.select',{'id':self.model.selection()['id']})
            self.model.details=not self.model.details;self.model.detail_offset=0
            if self.model.view==0 and not self.model.details:self.model.result_details=False
            self.application.invalidate()
        @keys.add('/',filter=normal)
        def search(event):self._edit('search')
        @keys.add(':',filter=normal)
        def command(event):self._edit('command')
        @keys.add('c',filter=normal & Condition(lambda:self.model.view==2))
        def resources(event):
            fields=self.model.resource_fields()[1]
            if fields:self.model.resource_index=next((i for i,item in enumerate(fields) if item.editable),0)
            else:self.model.notice='Ingen redigerbar nod är aktiv.'
            self.application.invalidate()
        for key,delta in [('+',1),('-',-1)]:
            def adjust(event,delta=delta):
                choice=self._selected_resource()
                if choice is not None and choice[1].percent is not None:
                    self._apply_resource(choice,choice[1].percent+delta)
            keys.add(key,filter=normal & Condition(lambda:self.model.resource_index is not None))(adjust)
        @keys.add('escape')
        def escape(event):
            if self.mode:self._end_edit()
            elif self.model.resource_index is not None:self.model.resource_index=None
            elif self.model.details:self.model.details=False;self.model.result_details=False
            elif self.model.query:self.model.query='';self.model.selected=0
            self.application.invalidate()
        @keys.add('r',filter=normal)
        def refresh(event):self.submit('wallet.refresh' if self.model.view==0 else 'status',{})
        @keys.add('a',filter=normal)
        def add(event):self._form('add')
        @keys.add('t',filter=normal)
        def token(event):self._form('token')
        @keys.add('n',filter=normal)
        def create(event):self._form('create')
        @keys.add('k',filter=normal)
        def backup(event):self._form('backup')
        @keys.add('o',filter=normal)
        def restore(event):self._form('restore')
        @keys.add('m',filter=normal)
        def recovery(event):
            if self.model.view==2 and self.model.resource_index is not None:
                if self.model.resource_fields()[0]=='protocol.node_resources':
                    self.submit('protocol.device_measure',{})
            else:self._form('recovery')
        @keys.add('g',filter=normal)
        def export_recovery(event):self._form('export_recovery')
        @keys.add('u',filter=normal)
        def public_refresh(event):
            if self.model.view==1:
                self.model.public_market=True;self.model.selected=0
                self.submit('marketplace.public',{'operation':{'action':'refresh'}})
        @keys.add('l',filter=normal)
        def market_source(event):
            if self.model.view==1:
                self.model.public_market=not self.model.public_market;self.model.selected=0
                self.model.details=False;self.model.result_details=False;self.application.invalidate()
        @keys.add('e',filter=normal)
        def receive(event):
            account=self.model.selection().get('account_id')
            if account:self.submit('wallet.receive',{'account_id':account})
            else:self.model.notice='Välj en tillgång med konto först.';self.application.invalidate()
        @keys.add('s',filter=normal)
        def send(event):self._form('send')
        @keys.add('f',filter=normal)
        def prepare(event):self._form('prepare' if self.model.view==0 else 'add')
        @keys.add('b',filter=normal)
        def benchmark(event):
            self._network_action('benchmark')
        @keys.add('v',filter=normal)
        def verify(event):
            self._network_action('verify')
        @keys.add('p',filter=normal)
        def start(event):
            self._network_action('start')
        @keys.add('x',filter=normal)
        def stop(event):
            self._network_action('stop')
        @keys.add('?',filter=normal)
        def help_key(event):self.submit('help',{})
        @keys.add('q',filter=normal)
        @keys.add('c-q')
        def quit_key(event):self._closing=True;self.application.exit()
        @keys.add('c-c')
        def interrupt(event):
            if self.mode:self._end_edit()
            else:self._closing=True;self.application.exit()
        self.application=Application(layout=layout,key_bindings=keys,full_screen=True,input=input,output=output,
            color_depth={'always':ColorDepth.TRUE_COLOR,'never':ColorDepth.DEPTH_1_BIT}.get(color),
            refresh_interval=None,terminal_size_polling_interval=.5 if os.name=='nt' else None,min_redraw_interval=.02,
            style=Style.from_dict(terminal_styles()),
            before_render=self._rendered)

    def _rendered(self,app):self.render_count+=1

    def _fragments(self):
        size=self.application.output.get_size()
        lines=self.model.frame(size.columns,max(8,size.rows-(1 if self.mode else 0)))
        fragments=[]
        resource_focus=self.model.view==2 and self.model.resource_index is not None
        selection_span=r'\[\d+(?:\.\d+)? %\]|' if resource_focus else ''
        outcomes=r'[+−][0-9]+(?: [0-9]{3})*'
        wallet_meter=r'▰+|[\u2801-\u28ff]+|\$[0-9]+(?: [0-9]{3})*(?:\.[0-9]+)?|' if self.model.view==0 else ''
        spans=rf'({selection_span}{wallet_meter}●[0-9A-Z?]|█+|→|(?<!\w){outcomes}(?= (?:utförda|avvisade)))'
        for index,line in enumerate(lines):
            suffix='\n' if index<len(lines)-1 else ''
            meter_index=0
            if index==1:
                fragments.extend(('class:accent' if part.startswith('[') else 'class:muted',part)
                                 for part in re.split(r'(\[[^\]]+\])',line) if part)
            else:
                for part in re.split(r'([╭╮╰╯─│]+)',line):
                    if not part:continue
                    text=part.strip()
                    style=''
                    if index==0:style='class:title'
                    elif part[0] in '╭╮╰╯─│':style='class:rule'
                    elif line.startswith('╭') or text.startswith(('BETALNINGSBLOCK','FÖRÄLDRALÄNKAR','RESURSGRÄNSER','SPARADE RESURSGRÄNSER')):style='class:section'
                    elif text.startswith('> '):style='class:currentrow'
                    elif self.model.view==0 and (text in {'SALDO','VERIFIERAT SALDO','SENAST VERIFIERAT SALDO','KONTO','TA EMOT','SENASTE AKTIVITET'} or text.startswith('PRISHISTORIK')):style='class:section'
                    elif self.model.view==0 and text.startswith('TILLGÅNG ') and text.endswith(' SALDO'):style='class:muted'
                    elif text.startswith(('Block/s','Utförda tx/s')):style='class:trace'
                    elif text.startswith('CPU-tak'):style='class:purple'
                    elif text.startswith('RAM-tak'):style='class:cyan'
                    producer_style='class:muted'
                    for span in re.split(spans,part):
                        if not span:continue
                        span_style=style
                        if re.fullmatch(r'●[0-9A-Z]',span):
                            producer_style=f'class:producer-{int(span[1],36)%len(PRODUCER_PALETTE)}'
                            span_style=producer_style
                        elif span.startswith('█') or span=='●?':span_style=producer_style
                        elif span.startswith('▰') and meter_index<3:
                            span_style=f'class:wallet-meter-{meter_index}'
                            meter_index+=1
                        elif self.model.view==0 and '\u2801'<=span[0]<='\u28ff':span_style='class:cyan'
                        elif self.model.view==0 and re.fullmatch(r'\$[0-9][0-9 .]*',span):span_style='class:title'
                        elif span=='→':span_style='class:cyan'
                        elif re.fullmatch(outcomes,span):span_style='class:positive' if span[0]=='+' else 'class:warning'
                        elif resource_focus and span.startswith('[') and span.endswith(' %]'):span_style='class:accent'
                        fragments.append((span_style,span))
            if suffix:fragments.append(('',suffix))
        return fragments

    def _view(self,index):
        self.model.view=index;self.model.selected=0;self.model.query='';self.model.details=False;self.model.detail_offset=0;self.model.result_details=False
        self.model.resource_index=None
        self.application.invalidate()

    def _network_action(self,action):
        if self.model.view!=2:return
        if self.model.protocol():
            if action=='stop':self.submit('protocol.node_stop',{})
            else:
                self.model.notice='DAGoblin: använd : och uttryckliga protocol.-kommandon.'
                self.application.invalidate()
            return
        command={'start':'network.start','stop':'network.stop','benchmark':'network.benchmark','verify':'network.selftest'}[action]
        self.submit(command,{'count':32} if action=='benchmark' else {})

    def _edit(self,mode):
        self.mode=mode;self.command_buffer.text='';self.application.layout.focus(self.editor)
        self.model.notice='Sökfilter, Enter för att använda' if mode=='search' else 'Kommando och JSON eller nyckel=värde; Enter kör'
        self.application.invalidate()

    def _end_edit(self):
        self.mode='';self.command_buffer.text='';self._resource_edit=None;self.application.layout.focus(self.body_window)

    def _selected_resource(self):
        command,fields=self.model.resource_fields();index=self.model.resource_index
        if index is not None and index<len(fields) and fields[index].editable:return command,fields[index]
        self.model.notice='Resursen kan inte ändras i den här noden.'
        self.application.invalidate()
        return None

    def _apply_resource(self,choice,percent=None):
        command,setting=choice
        if setting.automatic is not None:
            args={'automatic':not setting.automatic}
        else:
            if not 1<=percent<=setting.maximum:
                self.model.notice=f'Ange 1–{setting.maximum:g} %.'
                self.application.invalidate();return
            args={'percent':percent} if command=='protocol.node_cpu' else {'budget':{setting.name:percent}}
        if command=='protocol.node_resources':
            args.update(expected_revision=setting.revision,expected_epoch=setting.epoch)
        self.submit(command,args)

    def _accept(self,buffer):
        text=buffer.text;mode=self.mode;choice=self._resource_edit;self._end_edit()
        if mode=='search':self.model.query=safe_text(text,256);self.model.selected=0
        elif mode=='resource':
            choice=choice if choice is not None else self._selected_resource()
            if choice is not None:
                if re.fullmatch(r'\d{1,3}(?:[.,]\d{1,2})?',text.strip()):
                    self._apply_resource(choice,float(text.strip().replace(',','.')))
                else:self.model.notice='Ange ett procenttal.'
        else:
            try:command,args=parse_command(text);self.submit(command,args)
            except (ValueError,TypeError):self.model.notice='Ogiltigt kommando. ? visar tillgängliga kommandon.'
        self.application.invalidate()
        return True

    def submit(self,command,args):
        if self.model.busy or self._closing:return False
        self.model.busy=True;self.model.notice=command;self.application.invalidate()
        # Application cancels its own background tasks on exit. Keep this
        # operation alive until its worker returns before closing its service.
        self._task=asyncio.create_task(self._perform(command,args))
        return True

    async def _perform(self,command,args):
        try:
            if command=='__snapshot__':snapshot=await asyncio.to_thread(self.service.snapshot);result=None
            else:
                result=await asyncio.to_thread(self.service.dispatch,command,args)
                snapshot=await asyncio.to_thread(self.service.snapshot)
            self.model.state=public_value(snapshot);self.model.result=public_value(result)
            self._observe_startup(self.model.protocol())
            self._schedule_rate_expiry()
            if command=='protocol.device_measure':
                self.model.result=device_measurement_details(_object(self.model.result))
                self.model.resource_index=None
            if command=='protocol.work_renew_review' and isinstance(self.model.result,dict):
                review=self.model.result
                fields=('state','review_id','producer_slot','core_id','payment_count','total_amount_atomic',
                    'max_total_fee_atomic','original_core_unchanged','payment_signatures_unchanged',
                    'new_payment_signatures','maximum_additional_broadcasts','automatic_retry')
                self.model.result={name:review[name] for name in fields if name in review}
                self.model.result.update((name,value) for name,value in review.items() if name!='payment_ids')
                if 'payment_ids' in review:self.model.result['payment_ids']=review['payment_ids']
            if command=='help' and isinstance(self.model.result,dict):
                self.model.result['terminal_keys']={'alla':'1–3 flik, pilar välj, Enter detaljer, / sök, : kommando, r uppdatera, q avsluta',
                    'wallet':'a bevaka, n skapa, e ta emot, f förbered, s skicka granskad, t token, k backup, o återställ, m visa ord privat, g krypterad frasexport',
                    'marketplace':'a registrera, Enter välj, l lokalt/publikt, u uppdatera publik katalog',
                    'nätverk':'c resurser (m mät enhet), p starta, x stoppa, a/f förbered, s skicka granskad, v funktionstest, b mät 32 tx'}
            self.model.notice='Klart · '+command if command!='__snapshot__' else 'Redo · r uppdaterar'
            self.model.result_details=command not in {'__snapshot__','status','wallet.refresh','marketplace.public','marketplace.select','network.start','network.stop','lan.resources','protocol.node_cpu','protocol.node_resources'}
            if self.model.result_details:
                keep_network_view=command=='protocol.work_renew_review' and self.model.view==2
                self.model.details=not keep_network_view
                self.model.detail_offset=0
                if keep_network_view:
                    self.model.notice='Granska arbetsbevis · Enter öppnar eller stänger detaljerna'
        except Exception as error:self.model.notice=_error(error)
        finally:
            self.model.busy=False
            if not self._closing:self.application.invalidate()

    def _form(self,kind):
        if self.model.busy or self._closing or self._form_active:return
        if self.model.view==2 and self.model.protocol():
            self.model.notice='DAGoblin: använd : protocol.account_review, protocol.account_sign och protocol.submit_account.'
            self.application.invalidate();return
        self._form_active=True
        self._form_task=self.application.create_background_task(self._run_form(kind))

    def _from_worker(self,prompt,secret=False):
        if self._closing or self._loop is None:raise ValueError('TERMINAL_INTERACTIVE_INPUT_REQUIRED')
        # A synchronous service callback must never block the event loop itself.
        try:
            if asyncio.get_running_loop() is self._loop:raise ValueError('TERMINAL_INPUT_THREAD_REQUIRED')
        except RuntimeError:pass
        return asyncio.run_coroutine_threadsafe(self._prompt_interactive(prompt,secret),self._loop).result()

    def _secret_from_worker(self,prompt):return self._from_worker(prompt,True)

    def _confirm_from_worker(self,summary):return self._from_worker(summary,False)

    def _words_from_worker(self,words):
        if self._closing or self._loop is None:raise ValueError('TERMINAL_INTERACTIVE_INPUT_REQUIRED')
        try:
            if asyncio.get_running_loop() is self._loop:raise ValueError('TERMINAL_INPUT_THREAD_REQUIRED')
        except RuntimeError:pass
        return asyncio.run_coroutine_threadsafe(self._show_words_interactive(words),self._loop).result()

    async def _show_words_interactive(self,words):
        """A temporary private alternate screen; no model, history or stdout."""
        from prompt_toolkit.application import Application,in_terminal
        from prompt_toolkit.key_binding import KeyBindings
        from prompt_toolkit.layout import HSplit,Layout,Window
        from prompt_toolkit.layout.controls import FormattedTextControl
        from prompt_toolkit.styles import Style
        if (not isinstance(words,list) or len(words) not in (12,24) or
                any(not isinstance(word,str) or not word.isascii() or not word.isalpha() or len(word)>16 for word in words)):
            raise ValueError('TERMINAL_PRIVATE_WORDS_INVALID')
        fragments=[];control=None;private=None
        try:
          async with in_terminal():
            if self._closing:raise ValueError('TERMINAL_INTERACTIVE_INPUT_REQUIRED')
            size=self.application.output.get_size();rows=(len(words)+1)//2
            if size.columns<38 or size.rows<rows+6:raise ValueError('TERMINAL_PRIVATE_WORDS_ENLARGE_TERMINAL')
            fragments.extend([('class:title','PRIVAT ATERSTALLNINGSFRAS\n'),
                ('class:warning','Skriv av pa papper. Dela aldrig orden.\n\n')])
            for index in range(rows):
                left=str(index+1).rjust(2)+'. '+words[index]
                other=index+rows
                right=str(other+1).rjust(2)+'. '+words[other] if other<len(words) else ''
                fragments.append(('',left.ljust(19)+right+'\n'))
            fragments.append(('class:muted','\nEnter: undanlagt pa papper  Esc: avbryt'))
            control=FormattedTextControl(fragments,focusable=True)
            keys=KeyBindings()
            @keys.add('enter')
            def proceed(event):event.app.exit(result=True)
            @keys.add('escape')
            @keys.add('c-c')
            def cancel(event):event.app.exit(result=False)
            private=Application(layout=Layout(HSplit([Window(control,always_hide_cursor=True)])),
                key_bindings=keys,full_screen=True,erase_when_done=True,
                input=self.application.input,output=self.application.output,
                style=Style.from_dict(terminal_styles()),refresh_interval=None,
                terminal_size_polling_interval=None)
            self._private_application=private
            try:return await private.run_async()
            except (EOFError,KeyboardInterrupt):return False
            finally:
                # Remove private fragments before restoring the public app.
                control.text='';fragments.clear()
                private.renderer.erase()
                private.output.erase_screen();private.output.flush()
                self._private_application=None
        finally:
            if control is not None:control.text=''
            fragments.clear();control=None;private=None;self._private_application=None

    async def _prompt_interactive(self,prompt,secret):
        from prompt_toolkit import PromptSession,print_formatted_text
        from prompt_toolkit.application import in_terminal
        from prompt_toolkit.history import DummyHistory
        async with in_terminal():
            if self._closing:raise ValueError('TERMINAL_INTERACTIVE_INPUT_REQUIRED')
            session=PromptSession(history=DummyHistory(),input=self.application.input,output=self.application.output)
            self._interactive_prompt=session
            try:
                if secret:return await session.prompt_async(safe_text(prompt,512)+' ',is_password=True)
                print_formatted_text(safe_text(prompt,4096),output=self.application.output)
                answer=await session.prompt_async('Godkänn exakt denna åtgärd? Skriv ja: ')
                return answer.strip().casefold() in {'ja','yes'}
            except (EOFError,KeyboardInterrupt):
                if secret:raise ValueError('TERMINAL_SECRET_CANCELLED') from None
                return False
            finally:
                session.default_buffer.reset()
                self._interactive_prompt=None

    async def _run_form(self,kind):
        from prompt_toolkit import PromptSession,print_formatted_text
        from prompt_toolkit.application import in_terminal
        from prompt_toolkit.history import DummyHistory
        command=None;args={}
        try:
          async with in_terminal():
            session=PromptSession(history=DummyHistory(),input=self.application.input,output=self.application.output)
            async def ask(label,default=''):
                return await session.prompt_async(label+': ',default=default)
            try:
                if kind=='send' and self.model.view in {0,2}:
                    review=selected_transfer_review(self.model.state,self.model.selection(),self.model.view==2)
                    if not review:raise ValueError('NETWORK_PREPARE_FIRST')
                    print_formatted_text('\n'.join(detail_lines(public_value(public_transfer_review(review)),max(24,self.application.output.get_size().columns))),output=self.application.output)
                    consent=(await ask('Granska och fortsätt med denna låsta överföring? Skriv ja')).strip().lower()
                    if consent not in {'ja','yes'}:self.model.notice='Avbrutet';return
                    command='network.send' if self.model.view==2 else 'wallet.send';args={'id':review['id'],'review_digest':review['review_digest']}
                elif self.model.view==0 and kind=='create':
                    command='wallet.create';args={'label':await ask('Walletens namn'),
                        'method':(await ask('Forvaring PAPER eller AI','PAPER')).strip().upper(),
                        'count':int(await ask('Antal ord 12 eller 24','24')),
                        'purpose':(await ask('Roll TRADING eller STORAGE','TRADING')).strip().upper()}
                elif self.model.view==0 and kind=='backup':
                    command='wallet.backup';args={'pubkey':await ask('Walletens offentliga adress',self.model.selection().get('address','')),
                        'path':await ask('Sökväg till krypterad backup')}
                elif self.model.view==0 and kind=='restore':
                    mode=(await ask('Aterstall FRAS eller BACKUP','FRAS')).strip().upper()
                    if mode=='FRAS':
                        command='wallet.restore_phrase';args={'label':await ask('Kontonamn'),
                            'method':(await ask('Forvaring PAPER eller AI','PAPER')).strip().upper(),
                            'purpose':(await ask('Roll TRADING eller STORAGE','TRADING')).strip().upper()}
                    elif mode=='BACKUP':
                        command='wallet.restore';args={'path':await ask('Sökväg till krypterad backup'),'label':await ask('Kontonamn')}
                    else:raise ValueError('WALLET_RESTORE_MODE')
                elif self.model.view==0 and kind in {'recovery','export_recovery'}:
                    command='wallet.recovery' if kind=='recovery' else 'wallet.export_recovery'
                    args={'pubkey':await ask('Walletens offentliga adress',self.model.selection().get('address',''))}
                    if kind=='export_recovery':args['path']=await ask('Sokvag till krypterad frasbackup')
                elif self.model.view==0 and kind=='add':
                    command='wallet.watch';args={'chain_id':await ask('Nätverks-ID'),'address':await ask('Offentlig adress'),'label':await ask('Kontonamn (valfritt)')}
                elif self.model.view==0 and kind=='token':
                    command='wallet.import_token';args={'chain_id':await ask('Nätverks-ID'),'reference':await ask('Tokenreferens / kontrakt')}
                elif self.model.view==0 and kind=='prepare':
                    selected=self.model.selection()
                    if not selected.get('account_id'):raise ValueError('WALLET_SELECT_ASSET_FIRST')
                    command='wallet.prepare';args={'account_id':selected['account_id'],
                        'asset_id':selected.get('asset_id',''),
                        'recipient':await ask('Mottagarens offentliga adress'),'amount':await ask('Belopp')}
                elif self.model.view==2 and kind=='add':
                    accounts=self.model.rows();sender=self.model.selected
                    default_recipient=accounts[(sender+1)%len(accounts)].get('address','') if accounts else ''
                    command='network.prepare';args={'sender':int(await ask('Avsändarkonto (1–4)',str(sender+1)))-1,
                        'recipient':await ask('Mottagarens offentliga konto',default_recipient),'amount':await ask('Belopp','1')}
                elif self.model.view==1 and kind=='add':
                    command='marketplace.register';args={'listing':{'title':await ask('Namn'),'category':await ask('Kategori','ITEM'),
                        'material':await ask('Material','UNKNOWN'),'description':await ask('Beskrivning'),
                        'price_sol':await ask('Paperpris SOL (0 för ingen prissättning)','0')}}
                else:self.model.notice='Använd : och ? för fler funktioner.';return
            except (EOFError,KeyboardInterrupt):command=None;self.model.notice='Avbrutet'
            except (ValueError,KeyError):command=None;self.model.notice='Ogiltiga uppgifter; inget har skickats.'
          # The prompt is gone before a service worker can ask for approval.
          if command is not None:self.submit(command,args)
        finally:
            self._form_active=False
            if not self._closing:self.application.invalidate()

    def _close_private_surfaces(self,_future=None):
        self._closing=True
        if self._rate_expiry_timer is not None:
            self._rate_expiry_timer.cancel();self._rate_expiry_timer=None
        # PromptToolkit waits for in_terminal before run_async returns. Close
        # our nested app on the main future's completion, before that wait.
        for app in (self._private_application,
                    self._interactive_prompt.app if self._interactive_prompt is not None else None):
            if app is not None and app.is_running and app.future is not None and not app.future.done():
                if app is self._private_application:app.exit(result=False)
                else:app.exit(exception=EOFError)

    def _started(self):
        self.application.future.add_done_callback(self._close_private_surfaces)
        self._schedule_rate_expiry()
        self.submit('__snapshot__',{})
        self.application.create_background_task(self._refresh_protocol())

    def _observe_startup(self,protocol):
        failed=_startup_failure(_object(protocol.get('protocol_network')))
        if failed:self._startup_error=failed
        elif protocol.get('node_ready') is True:self._startup_error=''

    def _schedule_rate_expiry(self):
        if self._rate_expiry_timer is not None:
            self._rate_expiry_timer.cancel();self._rate_expiry_timer=None
        graph=_object(self.model.protocol().get('block_graph'))
        deadline=_rate_deadline(_object(graph.get('metrics')))
        if self._closing or deadline is None:return
        delay=deadline-time.monotonic()
        if delay>0:
            self._rate_expiry_timer=asyncio.get_running_loop().call_later(delay,self._expire_rate_display,deadline)

    def _expire_rate_display(self,deadline):
        self._rate_expiry_timer=None
        if time.monotonic()<deadline:
            self._schedule_rate_expiry()
        elif not self._closing and self.model.view==2:
            self.application.invalidate()

    async def _refresh_protocol(self):
        while not self._closing:
            await asyncio.sleep(1.5)
            view=self.model.view
            if (self._closing or view not in (0,2) or self.model.busy or self.mode or self._form_active
                    or _object(self.model.protocol().get('protocol_network')).get('active') is not True):
                continue
            operation=self._task
            command='wallet.status' if view==0 else 'protocol.status'
            try:
                snapshot=public_value(await asyncio.to_thread(self.service.dispatch,command,{}))
            except (OSError,ValueError,RuntimeError):
                continue
            if self._closing or self._task is not operation or self.model.view!=view or not isinstance(snapshot,dict):
                continue
            if view==0:
                if snapshot==self.model.state.get('wallet'):continue
                selected=self.model.selection().get('id')
                self.model.state['wallet']=snapshot
                if selected is not None:
                    self.model.selected=next((index for index,row in enumerate(self.model.rows())
                                              if row.get('id')==selected),self.model.selected)
            else:
                if snapshot==self.model.protocol():continue
                self.model.state.update(lan_dag=snapshot,parallel_dag=snapshot)
                self._observe_startup(snapshot)
                self._schedule_rate_expiry()
            self.application.invalidate()

    async def run_async(self,*,duration_seconds=None,report_start_failure=False):
        if duration_seconds is not None and (type(duration_seconds) is not int or not 1<=duration_seconds<=86400):
            raise ValueError('TERMINAL_FOREGROUND_DURATION_LIMIT')
        self._loop=asyncio.get_running_loop()
        deadline_ns=None if duration_seconds is None else time.monotonic_ns()+duration_seconds*10**9
        timer=None;timed_out=False;closing=None;startup_cleanup_error=None
        def stop_terminal():
            self._closing=True
            self._close_private_surfaces()
            if self._form_task is not None:self._form_task.cancel()
            future=self.application.future
            if future is not None and not future.done():self.application.exit()

        break_signal=getattr(signal,'SIGBREAK',None)
        handle_break=break_signal is not None and threading.current_thread() is threading.main_thread()
        if handle_break:
            previous_break=signal.signal(break_signal,lambda *_:self._loop.call_soon_threadsafe(stop_terminal))

        async def expire():
            nonlocal timed_out
            while (remaining:=deadline_ns-time.monotonic_ns())>0:
                await asyncio.sleep(remaining/10**9)
            timed_out=True
            # Forms own a local PromptSession inside in_terminal. Cancel it
            # before the main app waits for that context to leave.
            stop_terminal()
        try:
            set_deadline=getattr(self.service,'set_terminal_session_deadline',None)
            if deadline_ns is not None and callable(set_deadline):set_deadline(deadline_ns)
            self._observe_startup(self.model.protocol())
            if duration_seconds is not None:timer=asyncio.create_task(expire(),name='GG-terminal-duration')
            await self.application.run_async(pre_run=self._started)
            if report_start_failure and (self._task is None or self._task.done()):
                try:protocol=await asyncio.to_thread(self.service.dispatch,'protocol.status',{})
                except (OSError,ValueError,RuntimeError):pass
                else:self._observe_startup(_object(protocol))
        finally:
            # End an armed or running node operation before waiting for the
            # terminal's current command (which may itself be blocked on I/O).
            request_stop=getattr(self.service,'request_stop',None)
            if callable(request_stop):request_stop()
            if handle_break:signal.signal(break_signal,signal.SIG_DFL if previous_break is None else previous_break)
            if timer is not None:
                timer.cancel()
                try:await timer
                except asyncio.CancelledError:pass
            self._close_private_surfaces()
            # Close the owned private surface first; its callback returns only
            # after screen cleanup, before the service releases capture guard.
            # PromptToolkit has now drained in_terminal. On a deadline, close
            # signals owned native I/O before waiting for its service lane;
            # otherwise an in-flight command could outlive the finite session.
            if timed_out:closing=asyncio.create_task(asyncio.to_thread(self.service.close))
            try:
                if self._form_task is not None:
                    self._form_task.cancel()
                    try:await self._form_task
                    except asyncio.CancelledError:pass
                if self._task is not None:
                    try:await self._task
                    except asyncio.CancelledError:pass
            finally:
                try:
                    if closing is not None:await closing
                    else:await asyncio.to_thread(self.service.close)
                except Exception as error:
                    if not report_start_failure or not self._startup_error:raise
                    startup_cleanup_error=error
        if report_start_failure and self._startup_error:
            error=ValueError(self._startup_error)
            if startup_cleanup_error is not None:
                remember_cleanup_error(error,startup_cleanup_error)
            raise error


def _foreground_lan_transport(lan):
    """Stable local diagnostics, excluding healthy gossip's changing counters."""
    transport=_object(lan.get('transport'));counts=_object(transport.get('counters'))
    drops=_object(counts.get('admission_drops'));details=_object(lan.get('last_error_details'))
    def enum(value,allowed):return value if isinstance(value,str) and value in allowed else None
    def count(value):return value if type(value) is int and 0<=value<=2**53-1 else None
    stamp=lan.get('last_error_at');code=lan.get('last_error')
    if not (type(stamp) in {int,float} and 0<=stamp<=4102444800):stamp=None
    if not (isinstance(code,str) and re.fullmatch(r'GG_[A-Z0-9_]{1,80}',code)
            and not re.search(r'[0-9a-f]{16,}',code,re.I)):code=None
    return {'scope':'LOCAL_PEER_ONLY',
            'state':enum(transport.get('state'),{'ACTIVE','EXHAUSTED','STOPPED'}),
            'exhausted_reason':enum(transport.get('exhausted_reason'),{'','SESSION','BYTES','FRAMES'}),
            'counters':{'failures':count(counts.get('failures')),
                        'expected_closures':count(counts.get('expected_closures')),
                        'admission_drops':{reason:count(drops.get(reason)) for reason in ('RATE','HANDLERS','SESSION','BYTES')}},
            'last_failure':{'code':code,'at':stamp,'transport':{
                'operation':enum(details.get('operation'),{'PAGE','GET','INCOMING','TOKEN_STATUS','TOKEN_SYNC',
                    'TOKEN_SUBMIT','TOKEN_APPLY','CIRCLE_SIGN','CIRCLE_END','DAG_STRESS_PREPARE',
                    'DAG_STRESS_BEGIN','DAG_STRESS_STOP','DAG_STRESS_STATUS'}),
                'stage':enum(details.get('stage'),{'ACCEPT','CHECK','WAIT','CONNECT','AUTH','SEND','RECEIVE','VALIDATE','EXECUTE'}),
                'error_class':enum(details.get('error_class'),{'TimeoutError','ConnectionResetError','ConnectionRefusedError',
                    'BrokenPipeError','OSError','ValueError','TypeError','JSONDecodeError','Exception'})}}}


def _foreground_workload(value):
    """Job measurements are stable; growing ages must not flood an idle CLI."""
    source=_object(value);result={}
    for name,fields in (('local',('transactions','sign_ms','verify_ms','wall_ms')),
                        ('relay',('transactions','wall_ms','cpu_ms','cpu_sample_resolved'))):
        row=_object(source.get(name))
        result[name]={key:row[key] for key in fields if key in row} if row else None
    return result


def _foreground_production(value):
    source=_object(value)
    if not source:return None
    result={'basis':source.get('basis') if source.get('basis')=='LOCAL_OWN_PRODUCTION_NOT_NETWORK_CAPACITY' else None,
        'state':source.get('state') if source.get('state') in ('RUNNING','COMPLETE','STOPPED','ERROR','LIMIT_REACHED') else None}
    for key in ('blocks','transactions','elapsed_ms','bps','tps'):
        number=source.get(key)
        valid=type(number) is int if key in ('blocks','transactions') else type(number) in (int,float)
        result[key]=number if valid and math.isfinite(number) and 0<=number<=2**53-1 else None
    return result


def _foreground_peer_sync(lan):
    """Authenticated per-peer log observations, never global finality/ACK."""
    result=[];source=lan.get('peer_status',[])
    if not isinstance(source,list):return result
    for index,row in enumerate(source[:2]):
        row=_object(row);sync=_object(row.get('sync'));label=row.get('label')
        if (not isinstance(label,str) or not re.fullmatch(r'[A-Za-zÀ-ÖØ-öø-ÿ][A-Za-zÀ-ÖØ-öø-ÿ0-9 _-]{0,63}',label)
                or re.search(r'[0-9a-f]{16,}|[A-Za-z0-9]{24,}|secret|password|bearer|api[_ -]?key|token',label,re.I)):
            label='Peer '+str(index+1)
        state=sync.get('state')
        if state not in {'UNOBSERVED','CAUGHT_UP','CATCHING_UP','BLOCK_EXCEEDS_LOCAL_LIMIT','SCANNED_WITH_REFUSALS'}:state='UNOBSERVED'
        counts={key:sync.get(key) if type(sync.get(key)) is int and 0<=sync[key]<=4095 else None
                for key in ('received_records','remote_records','pending_records')}
        if (any(value is None for value in counts.values()) or
                counts['remote_records']-counts['received_records']!=counts['pending_records'] or
                state in ('CAUGHT_UP','SCANNED_WITH_REFUSALS') and counts['pending_records']!=0 or
                state=='CATCHING_UP' and counts['pending_records']==0):
            counts={key:None for key in counts};state='UNOBSERVED'
        extra_keys=('validated_prefix','declined_records','unresolved_records');extra={}
        if any(key in sync for key in extra_keys) or state=='SCANNED_WITH_REFUSALS':
            extra={key:sync.get(key) for key in extra_keys}
            if (counts['received_records'] is None or any(type(value) is not int or not 0<=value<=4095 for value in extra.values())
                    or not 0<=extra['validated_prefix']<=counts['received_records']
                    or not extra['unresolved_records']<=extra['declined_records']<=counts['received_records']
                    or extra['unresolved_records']>counts['received_records']-extra['validated_prefix']
                    or state=='CAUGHT_UP' and extra['unresolved_records']!=0
                    or state=='SCANNED_WITH_REFUSALS' and extra['unresolved_records']==0):
                extra={key:None for key in extra_keys};counts={key:None for key in counts};state='UNOBSERVED'
        result.append({'label':label,'state':state,'node_role':row.get('node_role') if row.get('node_role') in ('producer','replica','light') else None,
            **counts,**extra,'basis':'AUTHENTICATED_PEER_LOG_NOT_FINALITY'})
    return result


def foreground_summary(command, body):
    """Bounded public observations; no wallet refresh, peer or signing input."""
    body=_object(body)
    if command in {'protocol.run','protocol.connect','protocol.node_start','protocol.light_start','protocol.replica_restore_start','protocol.local_validator_start'}:
        network=_object(body.get('protocol_network'));lan=_object(body.get('lan'))
        observation_time=network.get('certified_observed_monotonic_ns') if body.get('node_ready') is True else None
        return {'schema':'gg.terminal.foreground.v1','engine':'DAGOBLIN_NATIVE_PROTOCOL','scope':'LOCAL_TESTNET_ACCEPTANCE',
            'state':body.get('state'),'node_role':network.get('node_role'),'connection_state':lan.get('connection_state','UNOBSERVED'),
            'certified_rule_version':network.get('certified_rule_version'),
            'authenticated_peers':len(lan.get('authenticated_peers',[])),'certificate_height':body.get('certificate_height'),
            'certified_blocks':body.get('certified_blocks'),'applied_payments':body.get('certified_transactions'),'rejected_payments':body.get('rejected_transactions'),
            **({'certified_observed_monotonic_ns':observation_time,'genesis_hash':body['genesis_hash'],
                'state_root':body['state_root'],'connection_generation':network.get('connection_generation')}
               if type(observation_time) is str and body.get('genesis_hash') and body.get('state_root') else {}),
            'registered_producers':body.get('producer_count'),'producer_records':[{key:row.get(key) for key in ('display_name','producer_key','owner_peer_key','node_key','platform','proposals','transactions','record_height')}
                for row in body.get('producers',[])[:32]],'own_accounts':body.get('own_financial_accounts',[])[:16],
            'economy':body.get('economic_state'),'fee_pot_atomic':body.get('fee_pot_atomic'),'worker_active':network.get('worker_active') is True,
            'own_journals':_object(network.get('own_journals')),'pools':network.get('pools',[])[:4],
            'resources':network.get('resources'),'connection':network.get('connection'),
            'local_history':body.get('local_history'),'archive_startup':network.get('archive_startup'),
            'local_validator_wallet':network.get('local_validator_wallet'),
            'recovery_startup':network.get('recovery_startup'),'node_ready':body.get('node_ready') is True,
            **({'recovery_step_progress':network['recovery_step_progress']} if _measured_recovery_step(body) is not None else {}),
            **({'gpu_work':network['gpu_work']} if isinstance(network.get('gpu_work'),dict) else {}),
            **({'certified_mining_window':network['certified_mining_window']} if isinstance(network.get('certified_mining_window'),dict) else {}),
            'consensus_signing':body.get('consensus_signing') is True,
            'operator_start':{key:_object(network.get('operator_start')).get(key)
                              for key in ('state','last_error','pending','startup_state_is_execution_receipt','diagnostic')},
            'resources':network.get('resources'),'proof_relay_resources':_object(network.get('proof_relay')).get('resources'),
            'payments_executed_from_transport_ack':False,'certificate_is_network_liveness':False,'last_error':network.get('last_error','')}
    if command in {'lan.start','lan.join_file','lan.resume'}:
        lan=_object(body.get('lan'));setup=_object(body.get('lan_setup'))
        tokens=_object(body.get('test_tokens'));circle=_object(body.get('token_circle'))
        participation=_object(lan.get('participation'))
        stress=_object(body.get('dag_stress'))
        stress_summary={key:stress[key] for key in (
            'state','role','elapsed_ms','duration_ms','transactions_per_block','interval_ms',
            'blocks','transactions','all_peers_synced','acknowledged_blocks','acknowledged_transactions',
            'acknowledged_bps','acknowledged_tps','stop_reason','last_error','convergence','measurement_scope') if key in stress}
        stress_summary['production']=_foreground_production(stress.get('production'))
        if isinstance(stress.get('workload'),dict):stress_summary['workload']=_foreground_workload(stress['workload'])
        stress_summary['node_workloads']=[{'label':row.get('label'),'workload':_foreground_workload(row['workload']),
            'production':_foreground_production(row.get('production'))}
            for row in stress.get('participants',[])[:3] if isinstance(row,dict) and isinstance(row.get('workload'),dict)]
        summary={'schema':'gg.terminal.foreground.v1','engine':'DAGOBLIN_PRIVATE_LAN',
                'scope':'PRIVATE_LAN_SESSION_EXPERIMENT','state':lan.get('state'),
                'endpoint':lan.get('endpoint'),'producer_count':lan.get('producer_count',body.get('producer_count',0)),
                'producer_slot_count':lan.get('producer_slot_count',body.get('producer_count',0)),
                'local_producer_indices':lan.get('local_producer_indices',[]),
                'candidate_peers':setup.get('invite_count',0),'configured_peers':lan.get('configured_peers',0),
                'authenticated_peers':len(lan.get('authenticated_peers',[])),
                'connection_state':lan.get('connection_state','UNOBSERVED'),'node_label':lan.get('label',''),
                'peer_sync':_foreground_peer_sync(lan),
                'participation':{**{key:participation.get(key) if type(participation.get(key)) is bool else None
                    for key in ('producer','replica','consensus_validator','native_full_observer','light_client','mining','financial_execution')},
                    'role':participation.get('role') if participation.get('role') in ('producer','replica','light') else None,
                    'verification_scope':participation.get('verification_scope') if participation.get('verification_scope') in
                        {'ALL_ADMITTED_DAG_TEST_TX','EMPTY_PROPOSALS_ONLY','SDK_CERTIFICATES_AND_RELEVANT_MEMBERSHIP',
                         'SDK_CERTIFICATES_ACCOUNT_STATE_AND_REQUESTED_MONETARY_RECEIPTS'} else None},
                'proposals':body.get('blocks_admitted',0),'canonical_finalized':body.get('canonical_finalized',0),
                'validated_dag_transactions':body.get('transactions_validated',0),
                'dag_test_transactions_enabled':stress.get('enabled') is True,
                'dag_stress':stress_summary,
                'dag_production':{**{key:_object(body.get('dag_production')).get(key) for key in
                    ('scope','state','duration_ms','transactions_per_block','interval_ms','elapsed_ms','worker_active','selected','stop_reason','last_error')},
                    'production':_foreground_production(_object(body.get('dag_production')).get('production'))},
                'test_tokens':tokens,'token_circle':circle,
                'dag_consensus':_object(body.get('dag_consensus')),
                'native_observers':_object(body.get('native_observers')),
                'ephemeral_keys':setup.get('ephemeral_keys',True),'new_pairing_after_restart':setup.get('new_pairing_after_restart',True),
                'storage':{key:_object(lan.get('storage')).get(key) for key in
                    ('enabled','profile','state','keys_encrypted_at_rest','restored','records','bytes','counts','record_limit','byte_limit','kind_limits','canonical_finality','whole_disk_rollback_protection')},
                'physical_hosts_verified':False,'transactions_enabled':lan.get('transactions_enabled') is True,
                'financial_transactions_enabled':False,'mainnet_enabled':False}
        if isinstance(lan.get('transport'),dict):summary['local_transport']=_foreground_lan_transport(lan)
        if isinstance(body.get('desktop_observation'),dict):summary['desktop_observation']=body['desktop_observation']
        if body.get('mode')=='SEGMENTED_SDK_CERTIFIED_VIEW':
            def exact_counter(value):
                return value if type(value) is str and re.fullmatch(r'0|[1-9][0-9]{0,18}',value) and int(value)<2**63 else None
            summary['segmented']={'certified_blocks':exact_counter(body.get('certified_blocks')),
                'certified_transactions':exact_counter(body.get('certified_transactions')),
                'client_full_history_replayed':body.get('local_full_history_replayed') is True,
                'scope':'SDK_CERTIFIED_ACTIVE_MEMBERSHIP'}
        if body.get('mode')=='FINANCIAL_SDK_CERTIFIED_VIEW':
            def financial_counter(value):
                return value if type(value) is str and re.fullmatch(r'0|[1-9][0-9]{0,18}',value) and int(value)<2**63 else None
            summary.update(scope='PRIVATE_LAN_FINANCIAL_SDK_EXPERIMENT',financial_transactions_enabled=True)
            summary['financial']={'certified_blocks':financial_counter(body.get('certified_blocks')),
                'applied_payments':financial_counter(body.get('certified_transactions')),
                'rejected_payments':financial_counter(body.get('rejected_transactions')),
                'own_accounts':[{key:row.get(key) for key in ('address','balance_atomic','nonce','exists','state_height','certificate_height','verification_scope') if key in row}
                    for row in body.get('own_financial_accounts',[])[:4] if isinstance(row,dict)],
                'client_full_history_replayed':body.get('local_full_history_replayed') is True,
                'scope':'SDK_CERTIFIED_ACCOUNT_STATE_AND_REQUESTED_MONETARY_RECEIPTS',
                'mining':False,'allocation':'FIXED_PRIVATE_TEST_ALLOCATION'}
            relay=_object(body.get('financial_account_relay'))
            if relay:
                summary['financial']['account_relay']={key:relay.get(key) for key in
                    ('enabled','state','producer_index','transactions_per_block','queued_or_working','receiving','retained_raw_bytes','last_error')}
                summary['financial']['account_relay']['outbound']=[{key:row.get(key) for key in
                    ('state','relay_peer','relay_request','relay_transport_accepted','producer_report','producer_report_is_execution_evidence')}
                    for row in relay.get('outbound',[])[:16] if isinstance(row,dict)]
        proofs=_object(body.get('dag_proofs'))
        if proofs:
            summary['proofs']={key:proofs.get(key) for key in ('state','role','certificate_height','canonical_order_complete',
                'proof_payload_bytes','durable_floor','last_error','accounts_certificate_height')}
            payload=_object(proofs.get('payload_recovery'))
            if type(payload.get('enabled')) is bool:
                progress={'enabled':payload['enabled'],'state':payload.get('state') if payload.get('state') in
                    ('IDLE','RECOVERING','STOPPED','FAULT','LIGHT_PROOFS_ONLY') else 'UNOBSERVED'}
                for key,limit in (('pending',24),('recovered_blocks',4095),('recovered_bytes',512*1024*1024)):
                    value=payload.get(key);progress[key]=value if type(value) is int and 0<=value<=limit else None
                phase=payload.get('phase');progress['phase']=phase if phase in ('IDLE','VERIFYING_REFERENCE','DOWNLOADING','VALIDATING') else 'UNOBSERVED'
                for key,limit in (('partial_records',8),('partial_downloaded_bytes',64*1024*1024),('partial_reserved_bytes',64*1024*1024)):
                    value=payload.get(key);progress[key]=value if type(value) is int and 0<=value<=limit else None
                if (progress['partial_downloaded_bytes'] is not None and progress['partial_reserved_bytes'] is not None
                        and progress['partial_downloaded_bytes']>progress['partial_reserved_bytes']):progress['partial_downloaded_bytes']=None
                error=payload.get('last_error','');progress['last_error']=error if isinstance(error,str) and re.fullmatch(r'GG_[A-Z0-9_]{1,90}',error) else ''
                summary['proofs']['payload_recovery']=progress
            summary['certified_test_accounts']=[{key:row.get(key) for key in ('display_name','balance_atomic','nonce','verification_scope')}
                for row in body.get('certified_test_accounts',[])[:2] if isinstance(row,dict)]
        resources=_object(body.get('dag_resources'))
        if resources:
            test=_object(resources.get('test'));plan=_object(resources.get('plan'))
            profile=_object(test.get('profile'))
            summary['local_resources']={'budget':resources.get('budget'),'test_state':test.get('state'),
                'estimated_tps':plan.get('estimated_tps'),'bottlenecks':plan.get('bottlenecks'),
                'relative_percent':{name:_object(row).get('relative_percent') for name,row in _object(plan.get('resources')).items()},
                'network_basis':profile.get('network_basis'),'last_error':test.get('last_error','') or profile.get('network_error','')}
        return summary
    if command=='dag.live_start':
        live=_object(body.get('live'))
        return {'schema':'gg.terminal.foreground.v1','engine':'DAGOBLIN_LOCAL',
                'scope':'LOCAL_RAM_SIGNED_PROPOSALS_NOT_PUBLIC_NETWORK',
                'state':body.get('state'),'producer_count':body.get('producer_count'),
                'proposals':body.get('blocks_admitted'),'validated_transactions':body.get('transactions_validated'),
                'canonical_finalized':body.get('canonical_finalized',0),
                'live_state':live.get('state'),'stop_reason':live.get('stop_reason','')}
    return {'schema':'gg.terminal.foreground.v1','engine':'BFT_LOCAL',
            'scope':'FIXED_LOCAL_VALIDATORS_NOT_PUBLIC_NETWORK',
            'state':body.get('state'),'online':body.get('online'),
            'height':body.get('height'),'state_height':body.get('state_height'),
            'physical_hosts':body.get('physical_hosts',1)}


def foreground_session(service, command, started, *, json_output=False, own_production=None,validator_profiles=None,
                       observer_profiles=None,observer_create=None,duration_seconds=None):
    """Keep an explicitly started owned lab or private LAN peer until Ctrl+C.

    One small status poll per second; unchanged summaries are not printed.
    There is no background daemon or automatic session restart.
    main() retains ownership and always closes the service on exit.
    """
    if command not in FOREGROUND_COMMANDS:
        raise ValueError('TERMINAL_FOREGROUND_LOCAL_START_REQUIRED')
    if duration_seconds is not None and (type(duration_seconds) is not int or not 1<=duration_seconds<=86400):
        raise ValueError('TERMINAL_FOREGROUND_DURATION_LIMIT')
    deadline=time.monotonic()+duration_seconds if duration_seconds is not None else None
    prior=None
    current=started
    pending=dict(own_production) if own_production is not None else None
    pending_validators=list(validator_profiles or [])
    pending_observers=list(observer_profiles or []);create_observers=set(observer_create or [])
    while True:
        if pending_validators and _object(current.get('dag_consensus')).get('anchor_bound') is True:
            requested=pending_validators;pending_validators=[]
            for profile in requested:current=service.dispatch('lan.validator_start',{'profile':profile})
        if pending_observers and _object(current.get('dag_consensus')).get('anchor_bound') is True:
            requested=pending_observers;pending_observers=[]
            for profile in requested:
                current=service.dispatch('lan.observer_create' if profile in create_observers else 'lan.observer_open',{'profile':profile})
                current=service.dispatch('lan.observer_start',{'profile':profile})
        if pending is not None and _object(current.get('lan')).get('state')=='READY':
            requested=pending;pending=None  # Consume before dispatch; no retry.
            current=service.dispatch('lan.dag_produce_start',requested)
        summary=foreground_summary(command,current)
        if pending is not None:summary['requested_own_production']={'state':'WAITING_FOR_PAIRED_SESSION',**pending}
        encoded=json.dumps(public_value(summary),ensure_ascii=False,allow_nan=False)
        if encoded!=prior:
            if json_output:print(encoded,flush=True)
            else:print('LOCAL · Ctrl+C stoppar den ägda sessionen · '+encoded,flush=True)
            prior=encoded
        if command.startswith('protocol.'):
            if code:=_startup_failure(_object(current.get('protocol_network'))):raise ValueError(code)
        remaining=deadline-time.monotonic() if deadline is not None else None
        if remaining is not None and remaining<=0:return
        time.sleep(min(1,remaining) if remaining is not None else 1)
        if deadline is not None and time.monotonic()>=deadline:return
        current=service.dispatch('protocol.status' if command.startswith('protocol.') else {
            'dag.live_start':'dag.status','lan.start':'lan.status','lan.join_file':'lan.status',
            'lan.resume':'lan.status'}.get(command,'network.status'),{})


def main(argv=None,service_factory=None):
    parser=argparse.ArgumentParser(description='GG Wallet, Marketplace och Nätverk i en riktig terminal.')
    parser.add_argument('--json',action='store_true',help='Skriv publik JSON; avslutar om --foreground saknas.')
    parser.add_argument('--check',action='store_true',help='Kontrollera CLI-miljön utan profilskapande, nodstart eller nätverk.')
    parser.add_argument('--menu',action='store_true',help='Enkel numrerad meny för nätverk, nodval och resurser.')
    parser.add_argument('--tui',action='store_true',help='Öppna den fullständiga terminalvyn i stället för startmenyn.')
    parser.add_argument('--connect',choices=('light','node'),help='Anslut till ett sparat nätverk som Light eller vanlig nod.')
    parser.add_argument('--once',action='store_true',help='Skriv aktuell vy en gång utan helskärm.')
    parser.add_argument('--command',help='Kör ett servicekommando; inget skal används.')
    parser.add_argument('--interactive',action='store_true',help='Behåll samma tjänst efter --command och öppna terminalvyn för fortsatta kommandon.')
    parser.add_argument('--args',default='{}',help='Publika kommandoargument som JSON-objekt; inga lösenord eller nycklar.')
    parser.add_argument('--foreground',action='store_true',help='Behåll uttryckligt dag.live_start, lan.start, lan.join_file, lan.resume eller lokalt network.start tills Ctrl+C; ingen daemon.')
    parser.add_argument('--duration-seconds',type=int,help='Stoppa en uttryckligt startad foreground- eller interaktiv session efter 1–86400 sekunder; annars tills Ctrl+C.')
    parser.add_argument('--own-production',metavar='JSON',help='Ett ändligt eget DAG-jobb när den parade LAN-sessionen är redo. JSON: duration_ms, transactions_per_block, interval_ms. Kräver --foreground lan.start/lan.join_file/lan.resume; styr bara denna process.')
    parser.add_argument('--bootstrap-file',help='Signerad publik LAN-bootstrap för lan.start; inga privata nycklar.')
    parser.add_argument('--bootstrap-out',help='Skapa en ny publik LAN-bootstrapfil vid --foreground lan.start; skriver inte över.')
    parser.add_argument('--invite-out',help='Skapa en ny signerad publik LAN-inbjudan vid --foreground lan.start; skriver inte över.')
    parser.add_argument('--validator-profile',action='append',default=[],metavar='NAMN',help='Öppna en befintlig skyddad validatorprofil och starta den när dess signerade LAN-kommitté är installerad. Kan upprepas, högst fyra.')
    parser.add_argument('--validator-create',action='append',default=[],metavar='NAMN',help='Skapa en ny skyddad validatorprofil före LAN-genesis och anmäl dess publika inbjudan. Kan upprepas, högst fyra.')
    parser.add_argument('--observer-profile',action='append',default=[],metavar='NAMN',help='Öppna och starta en befintlig full observer när den signerade LAN-kommittén är installerad. Noll rösträtt; högst två egna profiler.')
    parser.add_argument('--observer-create',action='append',default=[],metavar='NAMN',help='Skapa och starta en skyddad full observer när den signerade LAN-kommittén är installerad. Kräver beständig nodprofil; högst två.')
    parser.add_argument('--account-profile',action='append',default=[],metavar='NAMN',help='Öppna en befintlig skyddad kontoprofil för observation i den ägda LAN-sessionen. Signerar eller skickar inga betalningar. Högst sexton.')
    parser.add_argument('--view',choices=('wallet','marketplace','network'))
    parser.add_argument('--color',choices=('auto','always','never'),default='always',help='Styr accentfärger i den interaktiva terminalvyn.')
    parser.add_argument('--width',type=int,default=80)
    parser.add_argument('--height',type=int,default=24)
    parser.add_argument('--carrier',nargs=argparse.REMAINDER,metavar='ACTION',
                        help='Offline publika carrierfiler: discover, pack eller unpack; ingen sändning eller profilöppning.')
    args=parser.parse_args(argv)
    if args.carrier is not None:
        if any(value!=parser.get_default(name) for name,value in vars(args).items() if name!='carrier'):
            print(json.dumps({'state':'ERROR','error':'GG_CARRIER_ARGUMENT_CONFLICT','execution_asserted':False}),file=sys.stderr)
            return 1
        from backend.gg_carrier_cli import main as carrier_main
        return carrier_main(args.carrier)
    service=None;command=None;arguments={}
    try:
        if args.connect:
            if args.command or args.args != '{}':raise ValueError('TERMINAL_DUPLICATE_ARGUMENT')
            args.command='protocol.connect'
            args.args=json.dumps({'role':'LIGHT' if args.connect=='light' else 'REPLICA'})
            if not (args.json or args.foreground or args.interactive or args.duration_seconds is not None):
                args.menu=True
            elif not args.interactive:
                args.foreground=True
        if args.tui and (args.menu or args.command or args.json or args.once or args.check):
            raise ValueError('TERMINAL_MENU_ARGUMENTS')
        if not (args.command or args.json or args.once or args.check or args.tui or args.interactive or args.foreground
                or args.duration_seconds is not None) and sys.stdin.isatty() and sys.stdout.isatty():
            args.menu=True
        if args.menu and (args.json or args.once or args.check or args.foreground or args.interactive
                or args.duration_seconds is not None or args.command and not args.connect):
            raise ValueError('TERMINAL_MENU_ARGUMENTS')
        foreground_command=None;foreground_arguments=None;own_production=None
        public_files=bool(args.bootstrap_file or args.bootstrap_out or args.invite_out)
        validators=args.validator_profile+args.validator_create
        observers=args.observer_profile+args.observer_create
        account_profiles=args.account_profile
        if args.check:
            if (args.command or args.foreground or args.interactive or args.menu or args.tui or args.connect or args.duration_seconds is not None or args.once or public_files
                    or args.own_production is not None or validators or observers or account_profiles or args.args!='{}'):
                raise ValueError('TERMINAL_CHECK_READ_ONLY_REQUIRED')
            from backend.cli_readiness import check
            readiness=check()
            print(json.dumps(public_value(readiness),ensure_ascii=False,allow_nan=False,indent=None if args.json else 2))
            return 0 if readiness.get('ready') is True else 2
        if args.interactive:
            if (not args.command or args.json or args.once or args.foreground
                    or public_files or args.own_production is not None or validators or observers or account_profiles):
                raise ValueError('TERMINAL_INTERACTIVE_START_REQUIRED')
            if not (sys.stdin.isatty() and sys.stdout.isatty() and sys.stderr.isatty()):
                raise ValueError('TERMINAL_INTERACTIVE_INPUT_REQUIRED')
        if args.duration_seconds is not None and (not (args.foreground or args.interactive) or not 1<=args.duration_seconds<=86400):
            raise ValueError('TERMINAL_FOREGROUND_DURATION_LIMIT')
        extra=_argument_json(args.args)
        if not isinstance(extra,dict):raise ValueError('TERMINAL_ARGUMENT_OBJECT_REQUIRED')
        if args.command:command,arguments=parse_command(args.command,extra)
        if command in OFFLINE_COMMAND_ERRORS:
            if any(value != parser.get_default(name) for name, value in vars(args).items()
                   if name not in ('command', 'args', 'json')):
                raise ValueError(OFFLINE_COMMAND_ERRORS[command])
            from backend import gg_protocol_setup
            result = gg_protocol_setup.dispatch(None, command, arguments)
            print(json.dumps(result, ensure_ascii=False, indent=None if args.json else 2))
            return 0
        if args.interactive and args.duration_seconds is not None and command not in FOREGROUND_COMMANDS:
            raise ValueError('TERMINAL_FOREGROUND_LOCAL_START_REQUIRED')
        if len(validators)>4 or len(set(validators))!=len(validators):raise ValueError('GG_VALIDATOR_LOCAL_PROFILE_LIMIT')
        if len(observers)>2 or len(set(observers))!=len(observers):raise ValueError('GG_OBSERVER_LOCAL_PROFILE_LIMIT')
        if len(account_profiles)>16 or len(set(account_profiles))!=len(account_profiles):raise ValueError('GG_ACCOUNT_LOCAL_PROFILE_LIMIT')
        if args.foreground or public_files or args.own_production is not None or validators or observers or account_profiles:
            if not args.command or args.once:
                raise ValueError('TERMINAL_FOREGROUND_LOCAL_START_REQUIRED')
            foreground_command,foreground_arguments=command,arguments
            if validators and (not args.foreground or foreground_command not in {'lan.start','lan.join_file','lan.resume'}):
                raise ValueError('GG_VALIDATOR_FOREGROUND_LAN_REQUIRED')
            if observers and (not args.foreground or foreground_command not in {'lan.start','lan.join_file','lan.resume'}):
                raise ValueError('GG_OBSERVER_FOREGROUND_LAN_REQUIRED')
            if account_profiles and (not args.foreground or foreground_command not in {'lan.start','lan.join_file','lan.resume'}):raise ValueError('GG_ACCOUNT_FOREGROUND_LAN_REQUIRED')
            if observers and ('profile' not in foreground_arguments or foreground_arguments.get('node_role')=='light'):
                raise ValueError('GG_OBSERVER_PERSISTENT_OWNER_REQUIRED')
            if args.own_production is not None:
                if not args.foreground or foreground_command not in {'lan.start','lan.join_file','lan.resume'}:raise ValueError('GG_LAN_OWN_PRODUCTION_FOREGROUND_REQUIRED')
                own_production=_argument_json(args.own_production)
                defaults={'duration_ms':60000,'transactions_per_block':1,'interval_ms':1000}
                if not isinstance(own_production,dict) or set(own_production)-set(defaults):raise ValueError('GG_LAN_OWN_PRODUCTION_ARGUMENTS')
                own_production={**defaults,**own_production}
                for key,low,high in (('duration_ms',1000,600000),('transactions_per_block',1,50000),('interval_ms',0,60000)):
                    if type(own_production[key]) is not int or not low<=own_production[key]<=high:raise ValueError('GG_LAN_OWN_PRODUCTION_ARGUMENTS')
                if (foreground_arguments.get('allow_dag_transactions') is False or foreground_arguments.get('allow_test_tokens') is True
                        or foreground_arguments.get('node_role')=='replica'):
                    raise ValueError('GG_LAN_OWN_PRODUCTION_CONFLICTING_OPTIONS')
                if foreground_command!='lan.resume':foreground_arguments['allow_dag_transactions']=True
            if args.foreground and foreground_command not in FOREGROUND_COMMANDS:
                raise ValueError('TERMINAL_FOREGROUND_LOCAL_START_REQUIRED')
            if public_files and foreground_command!='lan.start':raise ValueError('GG_LAN_BOOTSTRAP_START_REQUIRED')
            if (args.bootstrap_out or args.invite_out) and not args.foreground:raise ValueError('GG_LAN_EXPORT_FOREGROUND_REQUIRED')
            if args.bootstrap_file:
                from backend.lan_dag_runtime import read_public_document
                if 'bootstrap' in foreground_arguments:raise ValueError('TERMINAL_DUPLICATE_ARGUMENT')
                foreground_arguments['bootstrap']=read_public_document(args.bootstrap_file,'bootstrap')
        starting_protocol=args.interactive and command in FOREGROUND_COMMANDS and command.startswith('protocol.')
        starting_light=starting_protocol and (command=='protocol.light_start' or command=='protocol.connect' and arguments.get('role')=='LIGHT')
        label='DAGoblin · Förbereder nodstarten' if starting_protocol else None
        if starting_light:label=lambda:_light_profile_status(arguments.get('settings_path'))
        display_options={'color':args.color} if args.color!='always' else {}
        interactive=not args.json and sys.stdin.isatty() and sys.stdout.isatty()
        def require_terminal():
            if not interactive:raise ValueError('TERMINAL_INTERACTIVE_INPUT_REQUIRED')
        def confirm(summary):
            require_terminal()
            with pause_startup():
                print(safe_text(summary,4096))
                return input('Godkänn exakt denna åtgärd? Skriv ja: ').strip().casefold() in {'ja','yes'}
        def secret(prompt):
            protected_profile=(args.foreground and foreground_command in {'lan.start','lan.join_file','lan.resume'}
                and 'profile' in (foreground_arguments or {}))
            protected_profile=protected_profile or (command in {'lan.transition_commit','lan.validator_transition_create','lan.transition_invite','lan.transition_prepare',
                'lan.observer_create','lan.observer_open','lan.observer_start','lan.account_create','lan.account_open'}
                and ('profile' in arguments or 'owner_profile' in arguments or bool(arguments.get('profiles'))))
            if protected_profile:
                if not (sys.stdin.isatty() and sys.stdout.isatty() and sys.stderr.isatty()):raise ValueError('TERMINAL_INTERACTIVE_INPUT_REQUIRED')
            else:require_terminal()
            import getpass
            with pause_startup():return getpass.getpass(safe_text(prompt,512)+' ')
        with show_start_status(label) as (show_stage,pause_startup):
            if service_factory is None:
                from backend.terminal_service import TerminalService
                service_factory=lambda:TerminalService(publish_observation=True)
            service=service_factory()
            # The service's default getpass must never read from redirected stdin.
            service.confirm=confirm;service.secret=secret
            if args.interactive:
                show_stage(light_start_progress(1) if starting_light else 'DAGoblin · Bearbetar startkommandot')
                service.dispatch(command,arguments)
                show_stage('DAGoblin · Läser nodstatus och öppnar terminalvyn')
                app=TerminalApp(service,**display_options)
                app.model.state=public_value(service.snapshot())
                if starting_light and app.model.protocol().get('node_ready') is True:show_stage(light_start_progress(3))
                view=args.view or ('network' if command.startswith('protocol.') else 'wallet')
                app.model.view=('wallet','marketplace','network').index(view)
        if args.interactive:
            service=None
            options={'duration_seconds':args.duration_seconds} if args.duration_seconds is not None else {}
            if starting_protocol:options['report_start_failure']=True
            asyncio.run(app.run_async(**options))
            return 0
        if args.menu:
            require_terminal()
            from backend.terminal_menu import run as run_menu
            def menu_write(text):
                print('\n'.join(safe_text(line,4096) for line in str(text).split('\n')))
            if args.connect:
                service.dispatch(command,arguments)
            if run_menu(service,read=input,write=menu_write)=='TUI':
                app=TerminalApp(service,**display_options)
                app.model.view=2
                service=None
                asyncio.run(app.run_async())
            return 0
        if args.command or args.once or args.json:
            if args.command:
                if args.foreground or public_files:command,arguments=foreground_command,foreground_arguments
                result=service.dispatch(command,arguments)
                for profile in validators:
                    result=service.dispatch('lan.validator_create' if profile in args.validator_create else 'lan.validator_open',{'profile':profile})
                for profile in account_profiles:result=service.dispatch('lan.account_open',{'profile':profile})
                if validators and command in {'lan.start','lan.join_file'} and _object(result.get('lan_setup')).get('coordinator') is not True:
                    result=service.dispatch('lan.announce',{})
                if args.bootstrap_out:service.dispatch('lan.export_bootstrap',{'path':args.bootstrap_out})
                if args.invite_out:service.dispatch('lan.export_invite',{'path':args.invite_out})
            else:result=service.snapshot()
            if args.json:print(json.dumps(public_value(result),ensure_ascii=False,allow_nan=False))
            elif args.command:print(json.dumps(public_value(result),ensure_ascii=False,indent=2,allow_nan=False))
            else:
                model=TerminalModel(state=public_value(result),view=('wallet','marketplace','network').index(args.view or 'wallet'),notice='Lokal status · --command help visar kommandon')
                print('\n'.join(model.frame(args.width,args.height)))
            if args.foreground:
                options={'own_production':own_production} if own_production is not None else {}
                if validators:options['validator_profiles']=validators
                if observers:options.update(observer_profiles=observers,observer_create=args.observer_create)
                if args.duration_seconds is not None:options['duration_seconds']=args.duration_seconds
                foreground_session(service,command,result,json_output=args.json,**options)
            return 0
        if not sys.stdin.isatty() or not sys.stdout.isatty():raise ValueError('TERMINAL_TTY_REQUIRED_USE_ONCE_OR_JSON')
        app=TerminalApp(service,**display_options);service=None
        app.model.view=('wallet','marketplace','network').index(args.view or 'wallet')
        asyncio.run(app.run_async())
        return 0
    except (KeyboardInterrupt,EOFError):return 130
    except Exception as error:
        code=_error(error)
        if args.json:print(json.dumps(_error_report(error)))
        else:print('GG: '+code,file=sys.stderr)
        return 1
    finally:
        if service is not None:
            try:service.close()
            except Exception as error:
                if args.json:print(json.dumps(_error_report(error)))
                else:print('GG: '+_error(error),file=sys.stderr)
                return 1


if __name__=='__main__':raise SystemExit(main())
