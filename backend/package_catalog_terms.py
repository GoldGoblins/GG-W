"""Bounded, passive offer declarations; source bytes never prove account access.

No prices, subscriptions or quotas are fetched here. Every imported observation
is a declaration. Only a separate native account receipt could verify access;
this catalog has no such integration and deliberately reports it as unknown.
"""
from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
import json
import math
from urllib.parse import urlsplit

SCHEMA = 'gg.workbench.catalog-terms.v1'
MAX_BYTES = 16 * 1024
MAX_AGE = timedelta(days=30)


def _fail():
    raise ValueError('PACKAGE_CATALOG_TERMS_INVALID')


def _text(value, *, optional=False, maximum=512):
    if optional and value is None:
        return None
    if (not isinstance(value, str) or not value.strip() or len(value) > maximum
            or any(ord(c) < 32 or ord(c) == 127 for c in value)):
        _fail()
    return value


def _mapping(value, required, optional=()):
    if not isinstance(value, dict) or set(value) - set(required) - set(optional) or set(required) - set(value):
        _fail()
    return value


def _date(value, *, optional=False):
    if optional and value is None:
        return None
    _text(value, maximum=40)
    try:
        parsed = datetime.fromisoformat(value)
        if parsed.utcoffset() is None:
            _fail()
        return parsed
    except (ValueError, OverflowError):
        _fail()


def _strings(value):
    if not isinstance(value, list) or len(value) > 16 or len(set(_text(s) for s in value)) != len(value):
        _fail()
    return list(value)


def _number(value):
    if value is not None and (type(value) not in (int, float) or not 0 <= value <= 10**15 or not math.isfinite(value)):
        _fail()
    return value


def _source(value):
    _mapping(value, ('url', 'checked_at', 'valid_until'))
    url = _text(value['url'], maximum=1024)
    try:
        parsed = urlsplit(url)
        if (parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password
                or parsed.query or parsed.fragment):
            _fail()
    except ValueError:
        _fail()
    checked = _date(value['checked_at'])
    expiry = _date(value['valid_until'], optional=True)
    if expiry and expiry < checked:
        _fail()
    return copy.deepcopy(value)


def normalize_terms(value):
    """Strict source schema; verification/authority claims are not import fields."""
    _mapping(value, ('schema', 'offers'))
    if value['schema'] != SCHEMA or not isinstance(value['offers'], list) or not 1 <= len(value['offers']) <= 16:
        _fail()
    offers = []
    for raw in value['offers']:
        _mapping(raw, ('id', 'provider', 'model', 'modalities', 'plan', 'source', 'period',
                       'price', 'access', 'quota', 'subscription', 'drift'))
        item = {key: _text(raw[key], optional=key == 'plan', maximum=200)
                for key in ('id', 'provider', 'model', 'plan')}
        item['modalities'] = _strings(raw['modalities'])
        item['source'] = _source(raw['source'])
        period = _mapping(raw['period'], ('starts_at', 'ends_at'))
        start, end = (_date(period[key], optional=True) for key in ('starts_at', 'ends_at'))
        if start and end and end < start:
            _fail()
        item['period'] = dict(period)
        price = _mapping(raw['price'], ('kind', 'basis', 'source'))
        if not isinstance(price['kind'], str) or price['kind'] not in {'SIGNUP_CREDIT', 'RECURRING_FREE_TIER', 'PAID', 'UNKNOWN'}:
            _fail()
        item['price'] = dict(kind=price['kind'], basis=_text(price['basis'], optional=True), source=_source(price['source']))
        access = _mapping(raw['access'], ('requirements', 'seat_type', 'admin_enable', 'api_credits', 'source'))
        item['access'] = dict(requirements=_strings(access['requirements']), source=_source(access['source']),
            **{key: _text(access[key], optional=True) for key in ('seat_type', 'admin_enable', 'api_credits')})
        quota = _mapping(raw['quota'], ('pool_id', 'capacity', 'remaining', 'unit', 'reset_at', 'rollover', 'source'))
        if quota['rollover'] is not None and type(quota['rollover']) is not bool:
            _fail()
        _date(quota['reset_at'], optional=True)
        item['quota'] = dict(pool_id=_text(quota['pool_id'], optional=True, maximum=200),
            capacity=_number(quota['capacity']), remaining=_number(quota['remaining']),
            unit=_text(quota['unit'], optional=True, maximum=100), reset_at=quota['reset_at'],
            rollover=quota['rollover'], source=_source(quota['source']))
        if (quota['remaining'] is not None and quota['capacity'] is not None
                and quota['remaining'] > quota['capacity']):
            _fail()
        subscription = _mapping(raw['subscription'], ('reported_plan', 'source'))
        item['subscription'] = dict(reported_plan=_text(subscription['reported_plan'], optional=True),
                                    source=_source(subscription['source']))
        drift = _mapping(raw['drift'], ('reported_status', 'source'))
        if not isinstance(drift['reported_status'], str) or drift['reported_status'] not in {'SUCCEEDED', 'FAILED', 'UNKNOWN'}:
            _fail()
        item['drift'] = dict(reported_status=drift['reported_status'], source=_source(drift['source']))
        offers.append(item)
    if len({item['id'] for item in offers}) != len(offers):
        _fail()
    result = dict(schema=SCHEMA, offers=offers)
    try:
        if len(json.dumps(result, ensure_ascii=False, allow_nan=False).encode('utf-8')) > MAX_BYTES:
            _fail()
    except (UnicodeError, ValueError):
        _fail()
    return result


def _source_age(source, now):
    checked = _date(source['checked_at'])
    expiry = _date(source['valid_until'], optional=True)
    if checked > now:
        return 'FUTURE_UNVERIFIED'
    return 'HISTORICAL' if now >= min(checked + MAX_AGE, expiry or checked + MAX_AGE) else 'RECENT_DECLARATION'


def terms_view(value, *, now=None):
    """Aging is a view, never deletion or modification of the preserved terms."""
    value = normalize_terms(value)
    now = datetime.now(timezone.utc) if now is None else now
    if not isinstance(now, datetime) or now.utcoffset() is None:
        _fail()

    rows = []
    for raw in value['offers']:
        item = copy.deepcopy(raw)
        ages = {'offer': _source_age(item['source'], now)}
        ages.update({key: _source_age(item[key]['source'], now) for key in ('price', 'access', 'quota', 'subscription', 'drift')})
        start, end = (_date(item['period'][key], optional=True) for key in ('starts_at', 'ends_at'))
        state = ('HISTORICAL' if end and now >= end else 'FUTURE_UNVERIFIED' if start and now < start else
                 'HISTORICAL' if 'HISTORICAL' in ages.values() else
                 'FUTURE_UNVERIFIED' if 'FUTURE_UNVERIFIED' in ages.values() else 'RECENT_DECLARATION')
        item.update(state=state, source_ages=ages, declared_price_kind=item['price']['kind'],
            current_price_kind=item['price']['kind'] if state == 'RECENT_DECLARATION' else 'UNKNOWN',
            verification=dict(connection='DOCUMENTED_DECLARATION', subscription='REPORTED_ONLY',
                offer='SOURCE_DECLARATION_ONLY', account_access='UNKNOWN', drift='REPORTED_ONLY'),
            usable_quota=None, action_authority='NONE')
        rows.append(item)
    return dict(schema=SCHEMA, offers=rows, quota_pools=quota_pool_view(rows),
        evaluated_at=now.isoformat(), maximum_source_age_days=MAX_AGE.days,
        account_access='UNKNOWN', usable_quota=None, runtime_verified=False, action_authority='NONE')


def quota_pool_view(offers):
    """Deduplicate projected observations across models AND package rows.

    Even consistent declared capacity is never account-verified usable capacity.
    No aggregate total is invented for unknown, expired or conflicting pools.
    """
    pools = {}
    for item in offers:
        q = item['quota']
        if q['pool_id'] is None:
            continue
        # A pool has meaning only within its provider; equal model names never
        # establish equivalence. Conflicting source observations stay unknown.
        key = (item['provider'], q['pool_id'])
        pool = pools.setdefault(key, dict(provider=key[0], pool_id=key[1], offers=[], observations=[]))
        pool['offers'].append(item['id'])
        pool['observations'].append((q, item['state']))
    for pool in pools.values():
        observed = pool.pop('observations')
        signatures = {json.dumps(q, sort_keys=True) for q, _ in observed}
        known = len(signatures) == 1 and all(state == 'RECENT_DECLARATION' for _, state in observed)
        q = observed[0][0]
        pool.update(state='CONSISTENT_DECLARATION' if known else 'UNKNOWN_OR_HISTORICAL',
            declared_remaining=q['remaining'] if known else None, unit=q['unit'] if known else None,
            usable_remaining=None, account_access='UNKNOWN', counted_once=True)
    return list(pools.values())


def attach_terms_history(packages, baselines):
    """Attach the latest explicit source snapshot by exact package identity.

    A failed or empty current declaration cannot overwrite this independent
    saved record. Name/model equality is deliberately not a history key.
    """
    now = datetime.now(timezone.utc)
    latest = {}
    ordered = sorted(baselines, key=lambda saved: _date(saved['created_at']), reverse=True)
    for saved in ordered:
        raw = saved.get('declaration', {}).get('catalog_terms')
        if raw is None:
            continue
        identity = saved['reference']['id']
        if identity not in latest or _date(saved['created_at']) > _date(latest[identity]['created_at']):
            latest[identity] = saved
    for row in packages:
        saved = latest.get(row['id'])
        if saved is not None:
            row['catalog_terms_history'] = dict(recorded_at=saved['created_at'],
                reference=copy.deepcopy(saved['reference']),
                evidence_scope='SAVED_LOCAL_SOURCE_BYTES_NOT_ACCOUNT_VERIFICATION',
                view=terms_view(saved['declaration']['catalog_terms']))
            def key(offer):
                return (offer['id'], offer['provider'], offer['model'], tuple(offer['modalities']), offer['plan'])
            relevant = {key(o) for o in saved['declaration']['catalog_terms']['offers']}
            relevant.update(key(o) for o in row.get('catalog_terms', {}).get('offers', []))
            known, known_price = {}, {}
            # Each independent access/price field retains its latest known source
            # snapshot. Saving a later failed/unknown observation cannot erase
            # earlier requirements. This is display history, never permission.
            for record in ordered:
                if record['reference']['id'] != row['id']:
                    continue
                for o in record.get('declaration', {}).get('catalog_terms', {}).get('offers', []):
                    identity = key(o)
                    if identity not in relevant:
                        continue
                    for section, fields, retained in (
                            ('access', ('requirements', 'seat_type', 'admin_enable', 'api_credits'), known),
                            ('price', ('kind', 'basis'), known_price)):
                        for field in fields:
                            value = o[section][field]
                            identity_field = (identity, field)
                            if (value in (None, '', []) or (section == 'price' and field == 'kind' and value == 'UNKNOWN')
                                    or identity_field in retained):
                                continue
                            source = o[section]['source']
                            checked = _date(source['checked_at'])
                            retained[identity_field] = dict(provider=o['provider'], model=o['model'],
                                modalities=copy.deepcopy(o['modalities']), plan=o['plan'], field=field,
                                value=copy.deepcopy(value), source=copy.deepcopy(source),
                                source_age=_source_age(source, now),
                                source_age_days=(now - checked).days if checked <= now else None,
                                recorded_at=record['created_at'], reference=copy.deepcopy(record['reference']))
            row['catalog_terms_history']['preserved_access'] = list(known.values())
            row['catalog_terms_history']['preserved_price'] = list(known_price.values())
    return packages
