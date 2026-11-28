"""Pure preflight for work derived from an already SDK-verified certificate.

The header at H authenticates the application state at h = H - 1. Native
CheckTx uses committed H, whose epoch or work anchor may already differ from
that state. This helper detects the known transition and optional remaining
headroom before a caller signs or makes its first transport attempt.

Callers MUST first SDK-verify this exact packet against its pinned trust. The
checks here are structural diagnostics, never a certificate verifier, signing
grant, admission or settlement proof. A ready result cannot rule out another
transition during mining, transport or proposal execution. Optional wall-clock
and headroom inputs only make the result more conservative; no protocol rule
or consensus state is changed. This module performs no IO or signing.
"""
from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
import re

from backend.gg_dag_checkpoint import certificate_tip


_MAX = 2**63 - 1
_DECIMAL = re.compile(r'0|[1-9][0-9]{0,18}')
_HASH = re.compile(r'[0-9a-f]{64}')
_TIME = re.compile(
    r'([0-9]{4})-([0-9]{2})-([0-9]{2})T'
    r'([0-9]{2}):([0-9]{2}):([0-9]{2})'
    r'(?:\.([0-9]{1,9}))?(Z|[+-][0-9]{2}:[0-9]{2})'
)
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
_BASE = {'schema', 'genesis', 'genesis_hash', 'state', 'signed_header'}


def _integer(value, maximum=_MAX, *, minimum=0):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError()
    return value


def _counter(value, maximum=_MAX, *, minimum=0):
    if type(value) is not str or not _DECIMAL.fullmatch(value):
        raise ValueError()
    return _integer(int(value), maximum, minimum=minimum)


def _time_ns(value):
    """Parse bounded RFC3339Nano without float or microsecond truncation."""
    if type(value) is not str or not 20 <= len(value) <= 35:
        raise ValueError()
    match = _TIME.fullmatch(value)
    if match is None:
        raise ValueError()
    year, month, day, hour, minute, second = map(int, match.groups()[:6])
    fraction, zone = match.groups()[6:]
    offset = timedelta()
    if zone != 'Z':
        hours, minutes = int(zone[1:3]), int(zone[4:6])
        if hours > 23 or minutes > 59:
            raise ValueError()
        offset = timedelta(hours=hours, minutes=minutes)
        if zone[0] == '-':
            offset = -offset
    stamp = datetime(year, month, day, hour, minute, second,
                     tzinfo=timezone(offset))
    delta = stamp - _EPOCH
    seconds = delta.days * 86400 + delta.seconds
    return _integer(seconds * 10**9 + int((fraction or '').ljust(9, '0')))


def certificate_time_ns(packet):
    """Read exact signed-header time after the caller SDK-verifies this packet.

    This structural conversion grants no freshness or certificate authority.
    It never substitutes application state time or a local receipt timestamp.
    """
    try:
        return _time_ns(packet['signed_header']['header']['time'])
    except (KeyError, TypeError, ValueError, OverflowError, AttributeError):
        raise ValueError('GG_PROTOCOL_CERTIFICATE_TIME') from None


def work_retry_head(sync_info):
    """Use owned status as a scheduling hint before a full SDK proof read."""
    try:
        if sync_info.get('catching_up') is not False:
            return None
        height=_counter(sync_info['latest_block_height'],minimum=1)
        observed=_time_ns(sync_info['latest_block_time'])
    except (KeyError,TypeError,ValueError,OverflowError,AttributeError):
        return None
    return height,observed


def _submission_reserve_ns(epoch_seconds, elapsed_ns):
    reserve=min(3*10**9,epoch_seconds*10**9//3)
    return reserve-min(reserve//3,elapsed_ns)


def submission_claim_reserve_ns(epoch_seconds, *, head_transport_ns=0):
    """Set aside local time for the protected producer and wallet writes."""
    reserve=_submission_reserve_ns(epoch_seconds,0)
    # An older immutable head may already use most of the epoch. Share its
    # available slack without consuming the whole opportunity to send it.
    slack=epoch_seconds*10**9-reserve-head_transport_ns
    return min(reserve//2,max(0,slack//2))


def submission_wire_limit(epoch_seconds, bytes_per_second, *, reserved_work_elapsed_ns=0, claim_reserve_ns=0,
                          epoch_headroom_ns=None):
    epoch_ns=epoch_seconds*10**9
    headroom=epoch_ns if epoch_headroom_ns is None else min(epoch_ns,epoch_headroom_ns)
    available=headroom-_submission_reserve_ns(epoch_seconds,reserved_work_elapsed_ns)-claim_reserve_ns
    return max(0,available)*bytes_per_second//(2*10**9)


def submission_wire_time_ns(wire_bytes, bytes_per_second):
    # Allow twice the packed batch size in the local deadline estimate.
    return (2*wire_bytes*10**9+bytes_per_second-1)//bytes_per_second


def _retained_producer_window(job, protocol, policy, height, epoch, maximum):
    job_epoch = _counter(job['epoch'])
    anchor = _counter(job['state_height'])
    expires = _counter(job['expires_height'])
    root, target = job['state_root'], job['network_target']
    if any(type(value) is not str or not _HASH.fullmatch(value) for value in (root, target)):
        raise ValueError()
    cursor = protocol.get('rule_upgrades') or {}
    marker = cursor.get('producer_work_receipt')
    prior = protocol.get('previous_producer_work')
    matches = (policy.get('environment') == 'TESTNET' and job_epoch + 1 == epoch
               and anchor <= height and expires == anchor + maximum
               and type(marker) is str and _HASH.fullmatch(marker) is not None and marker != '0' * 64
               and _counter(cursor['version']) >= 10 and prior == {
                   'epoch': job['epoch'], 'anchor_height': job['state_height'],
                   'anchor_root': root, 'target': target})
    return job_epoch, anchor, expires, matches


def _producer_overlap_ns(period):
    return min(5*10**9, period*10**9//2)


def retained_inclusion_height(packet, trust, job):
    """Return the signed inclusion height covered by already-sent producer work.

    The caller has verified the SDK packet and work's origin. This diagnostic
    has no local submission reserve and never authorizes a broadcast.
    """
    state = packet['state']
    protocol = state['protocol']
    genesis = trust['genesis']
    policy = genesis['protocol']
    if protocol.get('previous_producer_work') is None:
        return None
    period = _counter(policy['economics']['epoch_seconds'], minimum=1)
    epoch = _counter(protocol['economics']['next_epoch'])
    maximum = _counter(policy['max_work_heights'], 65536, minimum=8)
    _, anchor, expiry, matches = _retained_producer_window(job, protocol, policy, state['height'], epoch, maximum)
    height = state['height'] + 1
    if not matches or not anchor <= height <= expiry:
        return None
    epoch_start = (genesis['genesis_time_unix'] + epoch*period)*10**9
    if epoch_start <= certificate_time_ns(packet) < epoch_start + _producer_overlap_ns(period):
        return height
    return None


def assess_work_window(packet, trust, *, now_ns=None, headroom_blocks=0,
                       min_epoch_headroom_ns=0, max_certificate_age_ns=None,
                       submission=False, producer_anchor=True, reserved_work_elapsed_ns=0,
                       submission_transport_ns=0, claim_reserve_ns=0, retained_job=None):
    """Assess a previously SDK-verified packet; return a local wait reason.

    Zero headroom defaults detect only transitions already implied by header
    H. A caller may request extra blocks/time for its bounded operation. Supply
    now_ns explicitly to conservatively include elapsed wall time; this helper
    never reads the system clock. max_certificate_age_ns requires now_ns.

    Selected account/registry proof extensions are permitted: only the bare
    certificate fields are structurally pinned here. The caller must verify
    the complete selected proof itself. Invalid context/options raise rather
    than treating a malformed observation as a fresh work opportunity.

    submission=True additionally requires wall time and keeps a conservative
    local scheduling margin before both native anchor and epoch rotation. It
    changes no consensus validity rule and cannot guarantee proposal delivery.
    producer_anchor=False is for wallet work with its separately validated
    anchor. It skips only the producer anchor transition/headroom decisions;
    certificate parsing, epoch and freshness checks remain mandatory.
    A single in-flight producer attempt may count elapsed work against a
    reserve it already acquired for this exact certificate. Keep at least
    two thirds of the normal reserve for transport and leave proof age intact.
    Additional transport time is never spent by elapsed local work.
    Before the protected writes, claim_reserve_ns also accounts for the
    certificate age and epoch headroom expected after those writes.

    For submission only, retained_job may describe an already solved,
    authenticated producer job from the immediately preceding epoch. The
    caller still checks the original, signature, digest and current target.
    The opted-in result reports the job epoch and, when the retained context
    matches, the certified context_epoch. Ready still requires all guards.
    It cannot be used to derive or authorize new work for the old epoch.
    """
    try:
        _integer(headroom_blocks, 65536)
        _integer(min_epoch_headroom_ns)
        _integer(reserved_work_elapsed_ns)
        _integer(submission_transport_ns)
        _integer(claim_reserve_ns)
        if (type(submission) is not bool or submission and now_ns is None
                or type(producer_anchor) is not bool
                or (submission_transport_ns or claim_reserve_ns) and not submission
                or reserved_work_elapsed_ns and not (submission and producer_anchor)
                or retained_job is not None and not (submission and producer_anchor and isinstance(retained_job, Mapping))):
            raise ValueError()
        if now_ns is not None:
            _integer(now_ns)
        if max_certificate_age_ns is not None:
            _integer(max_certificate_age_ns)
            if now_ns is None:
                raise ValueError()
    except (ValueError, TypeError, OverflowError):
        raise ValueError('GG_PROTOCOL_WORK_WINDOW_OPTIONS') from None
    try:
        if not isinstance(packet, dict) or not isinstance(trust, dict):
            raise ValueError()
        fields = _BASE | ({'committee_transitions'} if 'committee_transitions' in packet else set())
        height, _ = certificate_tip({name: packet[name] for name in fields}, trust)
        genesis = trust['genesis']
        if genesis['schema'] != 'gg.native.genesis.v7':
            raise ValueError()
        start = _integer(genesis['genesis_time_unix'], _MAX // 10**9, minimum=1)
        policy = genesis['protocol']
        period = _counter(policy['economics']['epoch_seconds'], minimum=1)
        maximum = _counter(policy['max_work_heights'], 65536, minimum=8)
        state = packet['state']
        protocol = state['protocol']
        epoch = _counter(protocol['economics']['next_epoch'])
        anchor = _counter(protocol['work_anchor_height'], state['height'])
        root = protocol['work_anchor_root']
        if type(root) is not str or not _HASH.fullmatch(root):
            raise ValueError()
        state_time = _counter(protocol['time_ns'], minimum=start * 10**9)
        header_time = _time_ns(packet['signed_header']['header']['time'])
        if header_time < state_time or (state_time // 10**9 - start) // period != epoch:
            raise ValueError()
        signed_epoch = (header_time // 10**9 - start) // period
        if signed_epoch < epoch:
            raise ValueError()
        context_epoch = epoch
        rotation = anchor + maximum // 2
        grace = 0
        retained_matches = True
        if retained_job is not None:
            epoch, anchor, rotation, retained_matches = _retained_producer_window(
                retained_job, protocol, policy, state['height'], context_epoch, maximum)
            grace = _producer_overlap_ns(period)
    except (ValueError, TypeError, KeyError, OverflowError, RecursionError, AttributeError):
        raise ValueError('GG_PROTOCOL_WORK_WINDOW_CONTEXT') from None

    if submission:
        headroom_blocks=max(headroom_blocks,max(2,min(16,maximum//4)))
        reserve=_submission_reserve_ns(period,reserved_work_elapsed_ns)
        min_epoch_headroom_ns=max(min_epoch_headroom_ns,reserve+submission_transport_ns+claim_reserve_ns)
        max_certificate_age_ns=min(5*10**9,max_certificate_age_ns if max_certificate_age_ns is not None else 5*10**9)
    epoch_end = (start + (epoch + 1) * period) * 10**9 + grace
    observed_time = header_time if now_ns is None else max(header_time, now_ns)
    remaining_time = epoch_end - observed_time
    # advanceFinancialProtocol sets the new anchor to (h, state_root), using
    # strict H > A + M/2. This comparison also makes the context change explicit.
    changes_anchor = retained_job is None and height > rotation and (anchor, root) != (state['height'], state['state_root'])
    if signed_epoch != context_epoch:
        reason = 'CERTIFIED_EPOCH_ADVANCE_PENDING'
    elif not retained_matches:
        reason = 'WORK_CONTEXT_CHANGED'
    elif producer_anchor and changes_anchor:
        reason = 'CERTIFIED_ANCHOR_ADVANCE_PENDING'
    elif max_certificate_age_ns is not None and now_ns - header_time + claim_reserve_ns > max_certificate_age_ns:
        reason = 'CERTIFICATE_TOO_OLD'
    elif submission and (not producer_anchor or retained_job is not None) and header_time - now_ns > 5*10**9:
        reason = 'CERTIFICATE_FROM_FUTURE'
    elif producer_anchor and height + headroom_blocks > rotation:
        reason = 'WORK_ANCHOR_HEADROOM'
    elif remaining_time <= 0 or remaining_time < min_epoch_headroom_ns:
        reason = 'EPOCH_HEADROOM'
    else:
        reason = 'READY'
    result = {'ready': reason == 'READY', 'reason': reason,
              'state_height': state['height'], 'certificate_height': height,
              'epoch': epoch, 'signed_epoch': signed_epoch,
              'header_time_ns': header_time, 'anchor_height': anchor,
              'rotation_height': rotation,
              'last_work_height': rotation-headroom_blocks,
              'blocks_before_rotation': max(0, rotation - height),
              'epoch_end_ns': epoch_end, 'epoch_headroom_ns': remaining_time,
              'required_epoch_headroom_ns': min_epoch_headroom_ns}
    if retained_job is not None and retained_matches:
        result['context_epoch'] = context_epoch
    return result
