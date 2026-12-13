"""Consume preserved external Source reports as cited, scoped claims only.

No fetch, update, CVE inference or authority promotion. A local file may
attribute text to a vendor; this reader verifies bytes/citations, not that
the vendor authored it or that a system is globally updated/secure.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
from pathlib import Path
import time
from urllib.parse import urlsplit

SCHEMA='gg.runtime-vendor-notice.v1'
DOMAINS={'Microsoft':('microsoft.com',),'Fedora':('fedoraproject.org',),
         'Ubuntu':('ubuntu.com',),'Debian':('debian.org',),'LinuxKernel':('kernel.org',)}


def _fail():raise ValueError('RUNTIME_VENDOR_NOTICE_INVALID')


def _fields(value,keys):
    if not isinstance(value,dict) or set(value)!=set(keys):_fail()


def _text(value,limit,nullable=False):
    if nullable and value is None:return None
    from backend.research_source_reports import _text as source_text
    if not isinstance(value,str) or not value.strip() or len(value)>limit:_fail()
    source_text(value,limit)
    return value


def read_notice(path,environment):
    """Strict bounded existing public-file reader + existing Source envelope."""
    from backend.workbench_registry import _PackageReader,_package_json,_package_path_syntax
    from backend.platform_support import local_file_path
    from backend.research_source_reports import _decode,ROLE,SUMMARY_ROLE
    chosen=_package_path_syntax(local_file_path(str(path)))
    reader=_PackageReader(chosen.parent,max_file=128*1024,max_bytes=128*1024,max_files=1)
    text,file_reference=reader.read(chosen.name)
    document=_package_json(text)
    _fields(document,('schema','source_report','assessment'))
    if document['schema']!=SCHEMA:_fail()
    report=_decode(document['source_report'])
    source=report['external_source'];interpretation=report['interpretation']
    _fields(source,('role','origin','title','text','content_version','observed_at'))
    _fields(interpretation,('role','text','quote','quote_offset'))
    if source['role']!=ROLE or interpretation['role']!=SUMMARY_ROLE:_fail()
    original=_text(source['text'],65536);origin=_text(source['origin'],2048)
    _text(source['title'],200);_text(interpretation['text'],4000)
    if source['content_version']!=hashlib.sha256(original.encode('utf-8')).hexdigest():_fail()
    _text(source['observed_at'],80)
    try:
        declared_time=datetime.fromisoformat(source['observed_at'])
        if declared_time.utcoffset() is None:_fail()
    except (ValueError,OverflowError):_fail()
    assessment=document['assessment']
    _fields(assessment,('target','os','kernel','version_scope','distribution_id','distribution_version',
                        'vendor','claim','quote','quote_offset','scope','explanation'))
    if assessment['target'] not in ('HOST','GUEST') or assessment['claim'] not in ('AFFECTED','FIX_AVAILABLE','NOT_AFFECTED','UNKNOWN'):_fail()
    for key in ('os','kernel','vendor'):_text(assessment[key],200)
    for key in ('scope','explanation'):_text(assessment[key],2000)
    if assessment['vendor'] not in DOMAINS:_fail()
    quote=_text(assessment['quote'],2400);offset=assessment['quote_offset']
    if type(offset) is not int or offset<0 or original[offset:offset+len(quote)]!=quote:_fail()
    if (interpretation['quote']!=quote or interpretation['quote_offset']!=offset):_fail()
    if assessment['version_scope']=='RUNNING_KERNEL_ONLY':
        if assessment['distribution_id'] is not None or assessment['distribution_version'] is not None:_fail()
    elif assessment['version_scope']=='OS_RELEASE_AND_KERNEL':
        _text(assessment['distribution_id'],200);_text(assessment['distribution_version'],200)
    else:_fail()
    parsed=urlsplit(origin)
    if (parsed.scheme!='https' or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment
            or not any(parsed.hostname==domain or parsed.hostname.endswith('.'+domain) for domain in DOMAINS[assessment['vendor']])):_fail()
    target=environment.get('host',{}) if assessment['target']=='HOST' else environment.get('guest',{})
    distribution=environment.get('distribution') if assessment['target']=='HOST' else target.get('distribution')
    distribution=distribution or {}
    match=(bool(target.get('os')) and bool(target.get('kernel')) and target['os']==assessment['os'] and target['kernel']==assessment['kernel'])
    if assessment['target']=='GUEST' and target.get('state')!='OBSERVED':match=False
    if assessment['version_scope']=='OS_RELEASE_AND_KERNEL':
        match=match and distribution.get('id')==assessment['distribution_id'] and distribution.get('version')==assessment['distribution_version']
    vendor=(environment.get('vendor_assessment') or {}).get('vendor') if assessment['target']=='HOST' else {
        'fedora':'Fedora','ubuntu':'Ubuntu','debian':'Debian'}.get(distribution.get('id'))
    if assessment['vendor']=='LinuxKernel':
        match=match and target.get('os')=='Linux' and assessment['version_scope']=='RUNNING_KERNEL_ONLY'
        if target.get('os')=='Linux':vendor='LinuxKernel'
    else:match=match and vendor==assessment['vendor']
    now=time.time();age=now-declared_time.timestamp()
    source_age='FUTURE_UNVERIFIED' if age<0 else 'HISTORICAL' if age>=30*86400 else 'RECENT_DECLARED_SOURCE_TIME'
    state='CITED_CLAIM_MATCHES_OBSERVED_ENVIRONMENT' if match else 'TARGET_VERSION_OR_VENDOR_NOT_MATCHED'
    result=dict(state=state,source_role=ROLE,authority='NONE',source=source,assessment=assessment,
        source_time_kind='IMPORTED_DECLARED_OBSERVATION',source_age=source_age,
        source_age_seconds=max(0.,age) if age>=0 else None,local_read_at=now,
        file_reference=file_reference,matched=bool(match),update_status='UNKNOWN',security_status='UNKNOWN',
        attribution='LOCAL_PRESERVED_TEXT_ATTRIBUTED_TO_VENDOR_NOT_AUTHENTICATED',
        scope='Exact observed version fields only; cited external assertion, not a global update/security receipt')
    result['comparison']=dict(observed_os=target.get('os'),observed_kernel=target.get('kernel'),
        observed_distribution=distribution,declared_vendor=assessment['vendor'],observed_vendor=vendor,
        reason='EXACT_OBSERVED_VERSION_AND_VENDOR_MATCH' if match else 'TARGET_NOT_OBSERVED_OR_VERSION_VENDOR_MISMATCH')
    result['summary_lines']=['BEVARAT LEVERANTÖRSUNDERLAG · '+state,
        'Avser '+assessment['target']+' / '+assessment['os']+' / '+assessment['kernel']+' · '+assessment['version_scope'],
        'Lokalt återgivet leverantörspåstående: '+assessment['vendor']+' / '+assessment['claim']+' · '+source_age,
        'Originalkälla: '+origin+' · deklarerad källtid '+source['observed_at']+' · separat lokal lästid '+str(now),
        'Citat: '+quote,'Avgränsning: '+assessment['scope'],'Återgiven extern tolkning: '+assessment['explanation'],
        'Appens källkoppling: '+result['comparison']['reason']+' · observerad OS/kernel '+str(target.get('os'))+' / '+str(target.get('kernel')),
        'Källtext och version är bundna; leverantörsursprungets äkthet är inte verifierad. Uppdaterad/säker globalt: okänt. Ingen exekveringsbehörighet.']
    return result
