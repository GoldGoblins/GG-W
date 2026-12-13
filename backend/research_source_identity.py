"""Public source identity only; no fetching, alias discovery or authority."""
from __future__ import annotations

import re
from datetime import datetime
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit, urlunsplit

_SENSITIVE = re.compile(r'(?i)password|passwd|secret|token|authorization|api.?key|cookie|private.?key')
_TOKEN = re.compile(r'(?i)\b(?:gh[pousr]_[a-z0-9_]{20,}|github_pat_[a-z0-9_]{20,}|sk-[a-z0-9_-]{20,})\b')


def public_url(raw):
    if not isinstance(raw, str):
        raise ValueError('PUBLIC_URL_REQUIRED')
    raw = raw.strip().rstrip('.,;)')
    if len(raw) > 2048:
        raise ValueError('URL_TOO_LONG')
    if any(ord(c) < 32 or c.isspace() for c in raw):
        raise ValueError('PUBLIC_URL_REQUIRED')
    parts = urlsplit(raw)
    if parts.scheme.lower() not in {'http', 'https'} or not parts.hostname or parts.username or parts.password:
        raise ValueError('PUBLIC_URL_REQUIRED')
    if (_TOKEN.search(unquote(raw)) or
            any(_SENSITIVE.search(k) for text in (parts.query, parts.fragment)
                for k, _ in parse_qsl(text, keep_blank_values=True))):
        raise ValueError('CREDENTIAL_URL_REJECTED')
    host = parts.hostname.lower()
    port = parts.port
    if host in {'www.twitter.com', 'twitter.com', 'www.x.com', 'mobile.twitter.com', 'mobile.x.com'}:
        host = 'x.com'
    authority = '[' + host + ']' if ':' in host else host
    if port and (parts.scheme.lower(), port) not in {('https', 443), ('http', 80)}:
        authority += ':' + str(port)
    scheme, path = parts.scheme.lower(), parts.path or '/'
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
             if not k.lower().startswith('utm_') and k.lower() not in {'fbclid', 'gclid'}
             and not (host == 'x.com' and k.lower() in {'s', 't'})]
    if host == 'x.com' and ':' not in authority:
        match = re.fullmatch(r'/(?:[^/]+/status|i/web/status)/(\d+)(?:/(?:photo|video)/\d+)?/?', path)
        if match:
            scheme, path, query = 'https', '/i/web/status/' + match[1], []
    elif host == 'github.com' and ':' not in authority:
        match = re.fullmatch(r'/([^/]+)/([^/]+)(/.*)?', path)
        if match:
            owner, repo, suffix = match.groups()
            repo = re.sub(r'\.git$', '', repo, flags=re.I)
            path = '/' + owner.lower() + '/' + repo.lower() + (suffix or '').rstrip('/')
            scheme = 'https'
    return urlunsplit((scheme, authority, path, urlencode(query), ''))


def describe(origin):
    """Derived grouping never rewrites a stored identity or verifies a revision."""
    original = str(origin or '').strip()
    if '[ID]' in original:
        return dict(kind='LEGACY', resource_key=original, document_key=original,
                    repository_url='', file_path='', url_revision='', url_revision_kind='UNKNOWN',
                    identity_state='LEGACY_UNRECOVERABLE')
    if not original.lower().startswith(('http://', 'https://')):
        return dict(kind='LOCAL_OR_TOOL', resource_key=original, document_key=original,
                    repository_url='', file_path='', url_revision='', url_revision_kind='UNKNOWN',
                    identity_state='DECLARED_ORIGIN')
    canonical = public_url(original)
    parts = urlsplit(canonical)
    result = dict(kind='WEB', resource_key=canonical, document_key=canonical,
                  repository_url='', file_path='', url_revision='', url_revision_kind='UNKNOWN',
                  identity_state='DERIVED_URL')
    if parts.hostname == 'x.com' and parts.port is None:
        match = re.fullmatch(r'/i/web/status/(\d+)', parts.path)
        if match:
            result.update(kind='X_POST', resource_key='x-post:' + match[1], post_id=match[1])
    elif parts.hostname == 'github.com' and parts.port is None:
        match = re.fullmatch(r'/([^/]+)/([^/]+)(?:/(.*))?', parts.path)
        if match:
            owner, repo, suffix = match.groups()
            repository = 'https://github.com/' + owner + '/' + repo
            result.update(kind='REPOSITORY', repository_url=repository, resource_key=repository)
            segments = (suffix or '').split('/')
            if len(segments) >= 2 and segments[0] in {'blob', 'tree', 'commit'}:
                revision = segments[1]
                result.update(url_revision=revision,
                              url_revision_kind='URL_COMMIT' if re.fullmatch('[0-9a-fA-F]{40}', revision) else 'URL_REF_UNVERIFIED',
                              file_path='/'.join(segments[2:]) if segments[0] in {'blob', 'tree'} else '')
    return result


def navigation_capture(value):
    """Validate producer fields, without conferring provenance on caller data.

    Only the native browser's private save path records these fields as a
    browser observation. Public research operations cannot submit a capture.
    """
    fields={'schema','runtime_id','navigation_id','chain','final_url','http_status','captured_at','producer'}
    if not isinstance(value,dict) or set(value)!=fields or value['schema']!='gg.browser-navigation.v1':
        raise ValueError('REPOSITORY_NAVIGATION_FIELDS_INVALID')
    if (not isinstance(value['runtime_id'],str) or not re.fullmatch('[a-f0-9]{32}',value['runtime_id'])
            or not isinstance(value['navigation_id'],str) or not re.fullmatch('[1-9][0-9]{0,19}',value['navigation_id'])):
        raise ValueError('REPOSITORY_NAVIGATION_ID_INVALID')
    chain=value['chain']
    if not isinstance(chain,list) or not 1<=len(chain)<=16:
        raise ValueError('REPOSITORY_NAVIGATION_CHAIN_INVALID')
    from backend.web_session import url_allowed
    if any(not url_allowed(url) for url in [*chain,value['final_url']]):
        raise ValueError('REPOSITORY_NAVIGATION_AUTH_OR_PRIVATE')
    normalized=[public_url(url) for url in chain]
    final=public_url(value['final_url'])
    if normalized[-1]!=final or len(set(chain))!=len(chain):
        raise ValueError('REPOSITORY_NAVIGATION_CHAIN_INVALID')
    documents=[describe(url) for url in normalized]
    reserved={'login','logout','session','sessions','settings','auth','oauth','account','accounts','join','signup',
        'search','explore','topics','collections','marketplace','organizations','orgs','users','repositories',
        'notifications','issues','pulls','discussions','sponsors','pricing','security','about','contact','features','enterprise'}
    if any(not entry['repository_url'] or urlsplit(url).path.split('/')[1].lower() in reserved
            or not re.fullmatch('[A-Za-z0-9][A-Za-z0-9-]{0,38}',urlsplit(url).path.split('/')[1])
            or not re.fullmatch('[A-Za-z0-9_.-]{1,100}',urlsplit(url).path.split('/')[2])
            or urlsplit(url).path.split('/')[2] in {'.','..'} for url,entry in zip(normalized,documents)):
        raise ValueError('REPOSITORY_NAVIGATION_GITHUB_REQUIRED')
    if type(value['http_status']) is not int or not 200<=value['http_status']<300:
        raise ValueError('REPOSITORY_NAVIGATION_SUCCESS_REQUIRED')
    stamp=value['captured_at']
    if not isinstance(stamp,str) or len(stamp)>80:
        raise ValueError('REPOSITORY_NAVIGATION_TIME_INVALID')
    try:parsed=datetime.fromisoformat(stamp.replace('Z','+00:00'))
    except ValueError:raise ValueError('REPOSITORY_NAVIGATION_TIME_INVALID') from None
    if parsed.tzinfo is None:raise ValueError('REPOSITORY_NAVIGATION_TIME_INVALID')
    producer=value['producer']
    if (not isinstance(producer,dict) or set(producer)!={'native_library','python_source'}
            or any(not isinstance(digest,str) or not re.fullmatch('[a-f0-9]{64}',digest) for digest in producer.values())):
        raise ValueError('REPOSITORY_NAVIGATION_PRODUCER_INVALID')
    # File paths, commits and read revisions are never substituted by an alias.
    return dict(value,chain=normalized,final_url=final,original_url=chain[0],
        original_repository=documents[0]['repository_url'],canonical_repository=documents[-1]['repository_url'],
        original_document=documents[0],final_document=documents[-1],
        redirect_observed=len(normalized)>1,checked_fields_only=True)
