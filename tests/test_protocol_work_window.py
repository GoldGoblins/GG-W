"""Pure work-window arithmetic on structural fixtures, with no SDK/network.

Fixtures here are not certificates. These cases verify preflight arithmetic
and failure boundaries; real callers still need the independent SDK verifier.
No profile, private key, signing operation or test artifact is created.
"""
from copy import deepcopy
from datetime import datetime, timezone
import unittest
from unittest.mock import PropertyMock, patch

from backend.gg_protocol_work_window import assess_work_window, certificate_time_ns


START = 1700000000
NS = 10**9


def stamp(seconds, fraction=''):
    value = datetime.fromtimestamp(seconds, timezone.utc).strftime('%Y-%m-%dT%H:%M:%S')
    return value + ('.' + fraction if fraction else '') + 'Z'


def fixture(*, height=20, anchor=10, epoch=0, seconds=5, fraction=''):
    genesis = {'schema': 'gg.native.genesis.v7', 'genesis_time_unix': START,
               'protocol': {'max_work_heights': '64',
                            'economics': {'epoch_seconds': '10'}}}
    trust = {'genesis': genesis, 'genesis_hash': 'c' * 64}
    packet = {'schema': 'gg.consensus.proof.v1', **deepcopy(trust),
              'state': {'height': height, 'state_root': 'a' * 64,
                        'protocol': {'economics': {'next_epoch': str(epoch)},
                                     'time_ns': str((START + epoch * 10) * NS),
                                     'work_anchor_height': str(anchor),
                                     'work_anchor_root': 'b' * 64}},
              'signed_header': {'header': {'height': str(height + 1),
                                          'time': stamp(START + seconds, fraction)},
                                'commit': {'block_id': {'hash': 'd' * 64}}}}
    return packet, trust


def retained_fixture(*, height=20, period=10):
    packet, trust = fixture(height=height, anchor=height-1, epoch=1, seconds=period)
    for value in (packet, trust):
        value['genesis']['protocol'].update(environment='TESTNET', economics={'epoch_seconds': str(period)})
    prior = {'epoch': '0', 'anchor_height': '5', 'anchor_root': 'b' * 64, 'target': 'e' * 64}
    packet['state']['protocol'].update(
        time_ns=str((START + period) * NS),
        rule_upgrades={'version': '10', 'producer_work_receipt': 'c' * 64},
        previous_producer_work=prior,
    )
    job = {'epoch': prior['epoch'], 'state_height': prior['anchor_height'], 'state_root': prior['anchor_root'],
           'network_target': prior['target'], 'expires_height': '69'}
    return packet, trust, job


class WorkWindowTests(unittest.TestCase):
    def test_native_sync_height_belongs_to_the_current_process(self):
        from backend.gg_consensus_process import OwnedNativeRPC
        from backend.gg_protocol_node import OwnedProtocolNode
        node = OwnedProtocolNode.__new__(OwnedProtocolNode)
        node._node = {'process': object()}
        node.role = 'REPLICA'
        node.process_ready = lambda: True
        status = {'validator_info': {'voting_power': '0'},
                  'sync_info': {'catching_up': True, 'latest_block_height': '6693'}}
        with patch.object(OwnedNativeRPC, '_status', return_value=status):
            node._status()
            self.assertEqual(node.syncing_height(), '6693')
            self.assertFalse(node.sync_ready())
            node._node = {'process': object()}
            self.assertIsNone(node.syncing_height())
            for height in ('006693', '9223372036854775808', 6693, None):
                status['sync_info']['latest_block_height'] = height
                node._status()
                self.assertIsNone(node.syncing_height())
            status['sync_info'].update(catching_up=False, latest_block_height='60982')
            node._status()
            self.assertIsNone(node.syncing_height())
            self.assertTrue(node.sync_ready())

    def test_certificate_time_uses_exact_header_and_rejects_missing_or_malformed_time(self):
        packet, _ = fixture(seconds=5, fraction='123456789')
        expected = (START + 5) * NS + 123456789
        self.assertEqual(certificate_time_ns(packet), expected)
        packet['signed_header']['header']['time'] = '2023-11-14T23:13:25.123456789+01:00'
        self.assertEqual(certificate_time_ns(packet), expected)
        self.assertNotEqual(certificate_time_ns(packet), int(packet['state']['protocol']['time_ns']))
        for changed in (None, {}, {'signed_header': None}, {'signed_header': {'header': {}}},
                        {'signed_header': {'header': {'time': 1}}},
                        {'signed_header': {'header': {'time': '2023-11-14T22:13:25.1234567890Z'}}},
                        {'signed_header': {'header': {'time': '2023-02-30T22:13:25Z'}}}):
            with self.subTest(packet=changed), self.assertRaisesRegex(ValueError, '^GG_PROTOCOL_CERTIFICATE_TIME$'):
                certificate_time_ns(changed)

    def test_full_and_light_snapshots_keep_both_clocks_and_fail_closed_without_header_time(self):
        import threading
        from types import SimpleNamespace
        from backend.gg_protocol_node import OwnedProtocolNode
        from backend.gg_protocol_light import LightProtocolNode
        for node_type, role in ((OwnedProtocolNode, 'VALIDATOR'), (LightProtocolNode, 'LIGHT')):
            with self.subTest(role=role):
                packet, trust = fixture(seconds=5, fraction='123456789')
                trust['genesis'].update(chain_id='public-clock-fixture',financial_dag={'network_id': 'e' * 64})
                trust['genesis']['protocol']['environment'] = 'TESTNET'
                packet['state']['financial_dag'] = {'blocks': '3', 'applied': '2', 'rejected': '0'}
                packet['state']['protocol'].update(committee={'members': []}, producer_root={'count': '0'}, fee_pot_atomic='0')
                node = node_type.__new__(node_type)
                process = SimpleNamespace(pid=101)
                node._node = {'process': process}; node._sync_observation = (node._node, process, False, '0')
                node._lock = threading.RLock(); node.role = role; node.anchor = trust; node.node_key = 'c' * 64
                node.member = {'validator_key': node.node_key}; node._packet = packet; node._tip = (21, 'd' * 64)
                node.owner = SimpleNamespace(descriptor=lambda: {'public_keys': ['a' * 64]})
                node._fault = ''; node._last_error = ''; node._recovering = False; node._verified_at = None
                node._last_contact = None; node._peers = []; node._published_records = (); node.catchup_remaining = 0
                node.process_ready = lambda: True; node._alive = lambda: True
                node.resource_observation = lambda: {}; node.local_history_observation = lambda: {}
                before = deepcopy(packet)
                snapshot = node.snapshot()
                self.assertTrue(snapshot['node_ready'])
                self.assertEqual(snapshot['certificate_time_ns'], str((START + 5) * NS + 123456789))
                self.assertEqual(snapshot['certified_time_ns'], str(START * NS))
                self.assertEqual(packet, before)
                replacement = deepcopy(packet)
                replacement['signed_header']['header']['time'] = stamp(START + 6)
                replacement['state']['protocol']['time_ns'] = str((START + 1) * NS)
                replacement['state']['state_root'] = 'b' * 64
                with patch.object(node_type, '_packet', new_callable=PropertyMock, create=True) as current:
                    current.side_effect = [packet, replacement]
                    snapshot = node.snapshot()
                    self.assertEqual(current.call_count, 1)
                    self.assertEqual(snapshot['certificate_time_ns'], str((START + 5) * NS + 123456789))
                    self.assertEqual(snapshot['certified_time_ns'], str(START * NS))
                    self.assertEqual(snapshot['state_root'], 'a' * 64)
                for header in ({}, {'header': {'time': 'malformed'}}):
                    packet['signed_header'] = header
                    snapshot = node.snapshot()
                    self.assertIsNone(snapshot['certificate_time_ns'])
                    self.assertFalse(snapshot['node_ready']); self.assertFalse(snapshot['consensus_signing'])
                    self.assertEqual(snapshot['state_root'], 'a' * 64)
                    self.assertEqual(snapshot['certified_time_ns'], str(START * NS))

    def test_stable_window_is_diagnostic_ready_and_does_not_mutate_inputs(self):
        packet, trust = fixture()
        before = deepcopy((packet, trust))
        result = assess_work_window(packet, trust)
        self.assertTrue(result['ready'])
        self.assertEqual(result['reason'], 'READY')
        self.assertEqual(result['certificate_height'], 21)
        self.assertEqual(result['rotation_height'], 42)
        self.assertEqual(result['blocks_before_rotation'], 21)
        self.assertEqual(result['epoch_headroom_ns'], 5 * NS)
        self.assertEqual((packet, trust), before)

    def test_header_at_next_epoch_already_implies_changed_committed_context(self):
        for seconds in (10, 11, 100):
            packet, trust = fixture(seconds=seconds)
            with self.subTest(seconds=seconds):
                result = assess_work_window(packet, trust)
                self.assertFalse(result['ready'])
                self.assertEqual(result['reason'], 'CERTIFIED_EPOCH_ADVANCE_PENDING')

    def test_refresh_after_restart_waits_for_the_following_certificate(self):
        old, trust = fixture(seconds=100)
        self.assertFalse(assess_work_window(old, trust)['ready'])
        fresh, trust = fixture(epoch=10, seconds=101, anchor=19)
        self.assertTrue(assess_work_window(fresh, trust)['ready'])

    def test_anchor_rotation_uses_native_strict_greater_than(self):
        exact, trust = fixture(height=41)
        self.assertTrue(assess_work_window(exact, trust)['ready'])
        changed, trust = fixture(height=42)
        result = assess_work_window(changed, trust)
        self.assertEqual(result['reason'], 'CERTIFIED_ANCHOR_ADVANCE_PENDING')
        self.assertEqual(result['blocks_before_rotation'], 0)

    def test_optional_block_margin_can_wait_before_the_rotation(self):
        packet, trust = fixture(height=40)
        self.assertTrue(assess_work_window(packet, trust, headroom_blocks=1)['ready'])
        self.assertEqual(assess_work_window(packet, trust, headroom_blocks=2)['reason'],
                         'WORK_ANCHOR_HEADROOM')
        self.assertTrue(assess_work_window(packet, trust)['ready'])

    def test_odd_window_uses_integer_floor_division(self):
        packet, trust = fixture(height=41)
        packet['genesis']['protocol']['max_work_heights'] = '65'
        trust['genesis']['protocol']['max_work_heights'] = '65'
        self.assertEqual(assess_work_window(packet, trust)['rotation_height'], 42)
        packet['state']['height'] = 42
        packet['signed_header']['header']['height'] = '43'
        self.assertEqual(assess_work_window(packet, trust)['reason'],
                         'CERTIFIED_ANCHOR_ADVANCE_PENDING')

    def test_optional_epoch_margin_keeps_nanosecond_precision(self):
        packet, trust = fixture(seconds=9, fraction='999999999')
        result = assess_work_window(packet, trust, min_epoch_headroom_ns=1)
        self.assertTrue(result['ready'])
        self.assertEqual(result['epoch_headroom_ns'], 1)
        self.assertEqual(assess_work_window(packet, trust, min_epoch_headroom_ns=2)['reason'],
                         'EPOCH_HEADROOM')

    def test_explicit_wall_time_only_reduces_epoch_headroom(self):
        packet, trust = fixture()
        early = assess_work_window(packet, trust, now_ns=(START + 1) * NS)
        self.assertEqual(early['epoch_headroom_ns'], 5 * NS)
        late = assess_work_window(packet, trust, now_ns=(START + 10) * NS)
        self.assertEqual(late['reason'], 'EPOCH_HEADROOM')
        self.assertFalse(late['ready'])

    def test_explicit_age_limit_is_optional_and_exact(self):
        packet, trust = fixture()
        self.assertTrue(assess_work_window(packet, trust, now_ns=(START + 7) * NS)['ready'])
        self.assertTrue(assess_work_window(packet, trust, now_ns=(START + 7) * NS,
                                          max_certificate_age_ns=2 * NS)['ready'])
        result = assess_work_window(packet, trust, now_ns=(START + 7) * NS,
                                    max_certificate_age_ns=2 * NS - 1)
        self.assertEqual(result['reason'], 'CERTIFICATE_TOO_OLD')

    def test_timezone_offset_has_same_exact_signed_instant(self):
        packet, trust = fixture(seconds=5, fraction='123456789')
        expected = assess_work_window(packet, trust)['header_time_ns']
        packet['signed_header']['header']['time'] = '2023-11-14T23:13:25.123456789+01:00'
        self.assertEqual(assess_work_window(packet, trust)['header_time_ns'], expected)
        packet['signed_header']['header']['time'] = '2023-11-14T21:13:25.123456789-01:00'
        self.assertEqual(assess_work_window(packet, trust)['header_time_ns'], expected)

    def test_height_arithmetic_remains_exact_above_float_precision(self):
        height = 2**53 + 7
        packet, trust = fixture(height=height, anchor=height - 20)
        result = assess_work_window(packet, trust)
        self.assertEqual(result['certificate_height'], height + 1)
        self.assertEqual(result['rotation_height'], height + 12)
        self.assertEqual(result['blocks_before_rotation'], 11)
        self.assertTrue(result['ready'])

    def test_selected_record_extensions_are_allowed_without_trusting_them(self):
        packet, trust = fixture()
        packet.update(financial_registry={'test_only': 'not an SDK proof'},
                      expected_financial_registry={'namespace': 'producers', 'key': 'e' * 64},
                      committee_transitions=[])
        self.assertTrue(assess_work_window(packet, trust)['ready'])

    def test_invalid_options_fail_closed(self):
        packet, trust = fixture()
        cases = ({'headroom_blocks': True}, {'headroom_blocks': -1},
                 {'headroom_blocks': 65537}, {'min_epoch_headroom_ns': 0.5},
                 {'now_ns': True}, {'now_ns': 2**63},
                 {'max_certificate_age_ns': 1},
                 {'now_ns': START * NS, 'max_certificate_age_ns': -1},
                 {'submission':True},{'submission':1,'now_ns':START*NS})
        for options in cases:
            with self.subTest(options=options), self.assertRaisesRegex(ValueError, '^GG_PROTOCOL_WORK_WINDOW_OPTIONS$'):
                assess_work_window(packet, trust, **options)

    def test_submission_waits_with_live_packets_three_blocks_from_rotation(self):
        packet,trust=fixture(height=32273,anchor=32245,seconds=5)
        self.assertTrue(assess_work_window(packet,trust)['ready'])
        result=assess_work_window(packet,trust,now_ns=(START+5)*NS,submission=True)
        self.assertEqual(result['blocks_before_rotation'],3)
        self.assertEqual(result['reason'],'WORK_ANCHOR_HEADROOM')

    def test_submission_rechecks_elapsed_time_even_while_certificate_epoch_matches(self):
        packet,trust=fixture(height=20,anchor=10,seconds=5)
        self.assertTrue(assess_work_window(packet,trust,now_ns=(START+6)*NS,submission=True)['ready'])
        self.assertEqual(assess_work_window(packet,trust,now_ns=(START+8)*NS,submission=True)['reason'],'EPOCH_HEADROOM')
        self.assertEqual(assess_work_window(packet,trust,now_ns=(START+11)*NS,submission=True)['reason'],'CERTIFICATE_TOO_OLD')

    def test_claim_reserve_checks_certificate_age_at_the_end_of_local_writes(self):
        packet,trust=fixture(seconds=1)
        reserve=1_500_000_000
        boundary=(START+6)*NS-reserve
        self.assertTrue(assess_work_window(packet,trust,now_ns=boundary,submission=True,
            claim_reserve_ns=reserve)['ready'])
        self.assertTrue(assess_work_window(packet,trust,now_ns=boundary+1,submission=True)['ready'])
        self.assertEqual(assess_work_window(packet,trust,now_ns=boundary+1,submission=True,
            claim_reserve_ns=reserve)['reason'],'CERTIFICATE_TOO_OLD')

    def test_running_attempt_counts_elapsed_work_without_extending_certificate_freshness(self):
        packet,trust=fixture(seconds=3)
        prepared=(START+6)*NS+814_000_000
        self.assertTrue(assess_work_window(packet,trust,now_ns=prepared,submission=True)['ready'])
        next_check=prepared+331_000_000
        self.assertEqual(assess_work_window(packet,trust,now_ns=next_check,submission=True)['reason'],'EPOCH_HEADROOM')
        self.assertTrue(assess_work_window(packet,trust,now_ns=next_check,submission=True,
            reserved_work_elapsed_ns=331_000_000)['ready'])
        self.assertEqual(assess_work_window(packet,trust,now_ns=(START+8)*NS+1,submission=True,
            reserved_work_elapsed_ns=500_000_000)['reason'],'CERTIFICATE_TOO_OLD')
        packet,trust=fixture(seconds=6)
        self.assertEqual(assess_work_window(packet,trust,now_ns=(START+8)*NS+1,submission=True,
            reserved_work_elapsed_ns=5*NS)['reason'],'EPOCH_HEADROOM')

    def test_wallet_window_ignores_only_the_producer_anchor(self):
        for height in (40,42,100):
            packet,trust=fixture(height=height,anchor=10,seconds=5)
            with self.subTest(height=height):
                self.assertFalse(assess_work_window(packet,trust,now_ns=(START+5)*NS,submission=True)['ready'])
                self.assertTrue(assess_work_window(packet,trust,now_ns=(START+5)*NS,
                    submission=True,producer_anchor=False)['ready'])

    def test_wallet_window_keeps_epoch_age_and_time_headroom_guards(self):
        for seconds,now,reason in ((10,10,'CERTIFIED_EPOCH_ADVANCE_PENDING'),
                                   (5,11,'CERTIFICATE_TOO_OLD'),
                                   (6,0,'CERTIFICATE_FROM_FUTURE'),
                                   (8,8,'EPOCH_HEADROOM')):
            packet,trust=fixture(height=42,seconds=seconds)
            with self.subTest(reason=reason):
                result=assess_work_window(packet,trust,now_ns=(START+now)*NS,
                    submission=True,producer_anchor=False)
                self.assertEqual(result['reason'],reason)
        # The established default producer policy is unchanged.
        packet,trust=fixture(seconds=6)
        self.assertTrue(assess_work_window(packet,trust,now_ns=START*NS,submission=True)['ready'])
        with self.assertRaisesRegex(ValueError,'WORK_WINDOW_OPTIONS'):
            assess_work_window(packet,trust,producer_anchor=0)

    def test_submission_margin_scales_down_with_a_small_valid_window(self):
        packet,trust=fixture(height=11,anchor=10,seconds=0)
        for value in (packet,trust):
            value['genesis']['protocol']['max_work_heights']='8'
            value['genesis']['protocol']['economics']['epoch_seconds']='1'
        self.assertTrue(assess_work_window(packet,trust,now_ns=START*NS+100_000_000,submission=True)['ready'])

    def test_retained_job_uses_certified_previous_context_and_keeps_default_window(self):
        packet, trust, job = retained_fixture()
        now = (START + 11) * NS
        current = assess_work_window(packet, trust, now_ns=now, submission=True)
        self.assertEqual(current, assess_work_window(packet, trust, now_ns=now, submission=True, retained_job=None))
        self.assertEqual(current['epoch'], 1)
        self.assertEqual(current['epoch_end_ns'], (START + 20) * NS)
        self.assertNotIn('context_epoch', current)
        result = assess_work_window(packet, trust, now_ns=now, submission=True, retained_job=job)
        self.assertTrue(result['ready'])
        self.assertEqual((result['epoch'], result['context_epoch'], result['signed_epoch']), (0, 1, 1))
        self.assertEqual((result['anchor_height'], result['rotation_height'], result['last_work_height']), (5, 69, 53))
        self.assertEqual(result['epoch_end_ns'], (START + 15) * NS)

    def test_retained_job_is_independent_of_current_anchor_rotation(self):
        packet, trust, job = retained_fixture(height=35)
        packet['state']['protocol']['work_anchor_height'] = '0'
        now = (START + 11) * NS
        current = assess_work_window(packet, trust, now_ns=now, submission=True)
        self.assertEqual(current['reason'], 'CERTIFIED_ANCHOR_ADVANCE_PENDING')
        retained = assess_work_window(packet, trust, now_ns=now, submission=True, retained_job=job)
        self.assertTrue(retained['ready'])
        self.assertEqual(retained['rotation_height'], 69)

    def test_retained_job_requires_active_rule_immediate_epoch_and_exact_prior_metadata(self):
        for change, value in (('epoch', '1'), ('state_height', '6'), ('state_root', '1' * 64),
                              ('network_target', '1' * 64), ('expires_height', '70')):
            with self.subTest(field=change):
                self.assert_retained_context_mismatch(job_change={change: value})
        for cursor in ({'version': '9'}, {'version': '9', 'producer_work_receipt': 'c' * 64},
                       {'version': '10'}, {'version': '10', 'producer_work_receipt': '0' * 64},
                       {'version': '10', 'pending': {'producer_work_receipt': 'c' * 64}}):
            with self.subTest(cursor=cursor):
                self.assert_retained_context_mismatch(protocol_change={'rule_upgrades': cursor})
        self.assert_retained_context_mismatch(protocol_change={'previous_producer_work': None})
        self.assert_retained_context_mismatch(environment='MAINNET')

    def assert_retained_context_mismatch(self, *, job_change=None, protocol_change=None, environment=None):
        packet, trust, job = retained_fixture()
        job.update(job_change or {})
        packet['state']['protocol'].update(protocol_change or {})
        if environment is not None:
            for value in (packet, trust):
                value['genesis']['protocol']['environment'] = environment
        result = assess_work_window(packet, trust, now_ns=(START + 11) * NS, submission=True, retained_job=job)
        self.assertFalse(result['ready'])
        self.assertEqual(result['reason'], 'WORK_CONTEXT_CHANGED')
        self.assertNotIn('context_epoch', result)

    def test_retained_job_epoch_grace_is_half_open_and_keeps_transport_reserve(self):
        for period, grace in ((1, NS//2), (3, 1_500_000_000), (10, 5*NS), (20, 5*NS)):
            with self.subTest(period=period):
                packet, trust, job = retained_fixture(period=period)
                packet['signed_header']['header']['time'] = stamp(START + period, '000000001')
                options = {'submission': True, 'retained_job': job, 'submission_transport_ns': 1_000_000}
                cutoff = (START + period) * NS + grace
                start = assess_work_window(packet, trust, now_ns=(START + period) * NS+1, **options)
                self.assertTrue(start['ready'])
                self.assertEqual(start['epoch_end_ns'], cutoff)
                deadline = cutoff - start['required_epoch_headroom_ns']
                self.assertTrue(assess_work_window(packet, trust, now_ns=deadline, **options)['ready'])
                self.assertEqual(assess_work_window(packet, trust, now_ns=deadline+1, **options)['reason'], 'EPOCH_HEADROOM')
                for offset in (-1, 0, 1):
                    result = assess_work_window(packet, trust, now_ns=cutoff+offset, **options)
                    self.assertEqual(result['reason'], 'EPOCH_HEADROOM')
                    self.assertEqual(result['epoch_headroom_ns'], -offset)

    def test_retained_job_keeps_certificate_age_height_and_next_epoch_guards(self):
        packet, trust, job = retained_fixture()
        options = {'submission': True, 'retained_job': job}
        result = assess_work_window(packet, trust, now_ns=(START + 11) * NS,
                                    max_certificate_age_ns=NS//2, **options)
        self.assertEqual(result['reason'], 'CERTIFICATE_TOO_OLD')
        result = assess_work_window(packet, trust, now_ns=(START + 4) * NS, **options)
        self.assertEqual(result['reason'], 'CERTIFICATE_FROM_FUTURE')
        packet['signed_header']['header']['time'] = stamp(START + 20)
        result = assess_work_window(packet, trust, now_ns=(START + 20) * NS, **options)
        self.assertEqual(result['reason'], 'CERTIFIED_EPOCH_ADVANCE_PENDING')
        self.assertEqual((result['epoch'], result['context_epoch'], result['signed_epoch']), (0, 1, 2))
        for height, ready in ((52, True), (53, False), (68, False), (69, False)):
            with self.subTest(height=height):
                packet, trust, job = retained_fixture(height=height)
                result = assess_work_window(packet, trust, now_ns=(START + 11) * NS, **options)
                self.assertEqual(result['ready'], ready)
                self.assertEqual(result['reason'], 'READY' if ready else 'WORK_ANCHOR_HEADROOM')

    def test_retained_job_requires_submission_and_rejects_invalid_job_encodings(self):
        packet, trust, job = retained_fixture()
        for options in ({'retained_job': job}, {'submission': True, 'producer_anchor': False, 'retained_job': job},
                        {'submission': True, 'retained_job': []}):
            with self.subTest(options=options), self.assertRaisesRegex(ValueError, '^GG_PROTOCOL_WORK_WINDOW_OPTIONS$'):
                assess_work_window(packet, trust, now_ns=(START + 11) * NS, **options)
        for changes in ({'epoch': 0}, {'state_height': '05'}, {'expires_height': True}, {'state_root': ''}):
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, '^GG_PROTOCOL_WORK_WINDOW_CONTEXT$'):
                assess_work_window(packet, trust, now_ns=(START + 11) * NS,
                                   submission=True, retained_job={**job, **changes})

    def test_invalid_context_and_time_encodings_fail_closed(self):
        mutations = (
            lambda p, t: p['state'].update(height=True),
            lambda p, t: p['signed_header']['header'].update(height='22'),
            lambda p, t: p.update(genesis_hash='e' * 64),
            lambda p, t: p['state'].update(state_root='z' * 64),
            lambda p, t: p['state']['protocol'].update(work_anchor_height='21'),
            lambda p, t: p['state']['protocol'].update(work_anchor_height='010'),
            lambda p, t: p['state']['protocol'].update(work_anchor_root='z' * 64),
            lambda p, t: p['state']['protocol']['economics'].update(next_epoch='1'),
            lambda p, t: p['state']['protocol'].update(time_ns=str((START + 6) * NS)),
        )
        for change in mutations:
            packet, trust = fixture()
            change(packet, trust)
            with self.subTest(mutation=change), self.assertRaisesRegex(ValueError, '^GG_PROTOCOL_WORK_WINDOW_CONTEXT$'):
                assess_work_window(packet, trust)
        for value in ('2023-11-14T22:13:25.1234567890Z', '2023-11-14T22:13:25z',
                      '2023-11-14T22:13:60Z', '2023-11-14T22:13:25+01:60',
                      '2023-02-30T22:13:25Z', '2023-11-14T22:13:25',
                      '2023-11-14T22:13:25+24:00', True, '9' * 100000):
            packet, trust = fixture()
            packet['signed_header']['header']['time'] = value
            with self.subTest(time=str(value)[:40]), self.assertRaisesRegex(ValueError, '^GG_PROTOCOL_WORK_WINDOW_CONTEXT$'):
                assess_work_window(packet, trust)


if __name__ == '__main__':
    unittest.main()
