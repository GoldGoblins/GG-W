"""Offline tests. Never call a public pool or open a wallet."""
import base64
import json
import socket
import struct
import time
import unittest
from unittest.mock import Mock, patch

from backend.game_engine_mining import (
    FLEET, LANES, PAGES, MiningSession, Processors, capacity, lane_page, local_job, xyz_tasks,
)
from backend.game_engine_mining_pool import (
    DIFF_ONE, DirectPool, Job, MiningError, SoloPool, check_payout, hash256, payout_script,
)
from backend.game_engine_mining_worker import scan
from backend.game_engine_mining_hyperspace import (
    ATTEMPTS_PER_LANE, Hyperspace, LANES_PER_PACKET, LANES_PER_PAGE, virtual_work,
)
from backend.bitcoin_address import b58encode


def address(version=5):
    raw = bytes([version]) + bytes(range(20))
    return b58encode(raw + hash256(raw)[:4])


def notify():
    script = payout_script(address())
    left = struct.pack('<IB32sIB', 2, 1, bytes(32), 0xffffffff, 12) + b'\x03\xa0\xbb\x0d'
    right = (struct.pack('<IBQB', 0xffffffff, 1, 312500000, len(script))
             + script + bytes(4))
    return ['1', bytes(range(32)).hex(), left.hex(), right.hex(), ['44'*32],
            '20000000', '1702abcd', '60987654', True]


def benchmark_packets():
    """Local comparison only. Same header, ranges and device, alternating order."""
    job = Job(bytes(range(76)), 0, 0, 1 << 239)
    span = 128 * LANES
    seconds = [0., 0.]
    batches = 96
    with Hyperspace() as hardware:
        def dispatch(compact, start):
            if compact:
                return hardware.packet(job, start // ATTEMPTS_PER_LANE, span)
            return hardware.batch([(job, i, i+LANES) for i in range(start, start+span, LANES)])

        for compact in (False, True):
            dispatch(compact, batches*span)
        matches = 0
        for i in range(batches):
            samples = []
            for compact in (i % 2, 1-i % 2):
                begin = time.perf_counter()
                result = dispatch(compact, i*span)
                seconds[compact] += time.perf_counter()-begin
                assert result['total'] == span and result['restored']
                samples.append(sorted((n,h) for _,n,h in result['hits']))
            assert samples[0] == samples[1]
            matches += len(samples[0])
        print(hardware.vendor, 'attempts/format', batches*span, 'matching hits', matches)
        for mode, elapsed in zip(('rows','packet'),seconds):
            print(mode, 'seconds', round(elapsed,5), 'MH/s', round(batches*span/elapsed/1e6,3))
    print('scratch reclaimed', hardware.runtime.close()['scratch_bytes_before_cleanup'])


class ProofOfWorkTests(unittest.TestCase):
    def test_virtual_gpu_domain_is_contiguous_and_bounded(self):
        self.assertEqual(FLEET * ATTEMPTS_PER_LANE, 5_000_000_000_000_000)
        self.assertEqual(FLEET % LANES_PER_PAGE, 0)
        self.assertEqual(LANES_PER_PAGE % LANES_PER_PACKET, 0)
        self.assertEqual(virtual_work(0), (0,0,4_000_000))
        self.assertEqual(virtual_work(LANES_PER_PAGE-1), (0,3_999_999_000,1000))
        self.assertEqual(virtual_work(LANES_PER_PAGE), (1,0,4_000_000))
        self.assertEqual(virtual_work(FLEET-1), (1_249_999,3_999_999_000,1000))
        for lane in (-1, FLEET, True):
            with self.assertRaises(MiningError):
                virtual_work(lane)

    def test_compact_receipt_rejects_bad_metadata_and_duplicate_hits(self):
        job = Job(bytes(76), 0, 0, 2**256-1)
        valid = [0]*96
        valid[1:9] = struct.unpack('>8I',hash256(bytes(76)+struct.pack('<I',9))[::-1])
        valid[95] = 10
        for field in ({95:9}, {89:5}, {0:81}, {0:2,9:1,10:1}, {0:1,9:10}, {91:1}, {1:0}):
            words = list(valid)
            for i, v in field.items():
                words[i] = v
            with self.assertRaises(MiningError):
                result = dict(receipt=base64.b64encode(struct.pack('<96I',*words)))
                Hyperspace._receipt(result,job,0,10,(0,0))

    def test_compact_gpu_and_reference_agree(self):
        with Hyperspace() as hardware:
            for lane, count, share in ((0,80,2**256-1), (200,3001,1<<249), (FLEET-1,1000,1<<249)):
                prefix = bytes(range(76))
                job = Job(prefix, 0, 0, share)
                result = hardware.packet(job, lane, count)
                _, first, _ = virtual_work(lane)
                expected = scan(prefix,first,first+count,share)
                self.assertEqual(result['uploadBytes']+result['readbackBytes'],512)
                self.assertEqual((result['total'],result['nonce'],result['digest']),expected[:3])
                self.assertEqual(sorted((n,h) for _,n,h in result['hits']),expected[-1])
                self.assertTrue(result['restored'])
            with self.assertRaises(MiningError):
                hardware.packet(job,FLEET-1,1001)

    def test_compact_pool_page_retires_old_descriptor(self):
        pool = DirectPool(address())
        pool.sock = Mock()
        pool.receive(dict(id=1, result=[[], '01020304', 4]))
        pool.receive(dict(id=2, result=True))
        pool.receive(dict(method='mining.notify', params=notify()))
        original = pool.job
        current = pool.variant(1, sequential=True)
        self.assertEqual(len(pool.variants),1)
        self.assertNotEqual(current.prefix, original.prefix)
        self.assertIs(current, pool.variant(1,sequential=True))
        with self.assertRaises(MiningError):
            pool.submit(original, 1)

    def test_directpool_shared_template_and_login(self):
        pool = DirectPool(address(0))
        with patch('backend.game_engine_mining_pool.socket.create_connection') as connect:
            pool.connect(lambda: False)
            connect.assert_called_once_with(('stratum.directpool.io',3333), timeout=5)
            requests = [json.loads(c.args[0]) for c in pool.sock.sendall.call_args_list]
            self.assertEqual(requests[1]['params'], [address(0), 'x'])
            self.assertEqual(requests[2]['method'], 'mining.suggest_difficulty')
            pool.receive(dict(id=1, result=[[], '01020304', 4]))
            pool.receive(dict(id=2, result=True))
            args = notify()
            pool.receive(dict(method='mining.notify', params=args))
            self.assertEqual(pool.job.height, 900000)
            self.assertNotEqual(pool.job.share, pool.job.target)
            args[3] = args[3][:-4]
            with self.assertRaises(MiningError):
                pool.receive(dict(method='mining.notify', params=['new']+args[1:]))
            pool.close()

    def test_xyz_batch_limits_and_page_boundaries(self):
        job = local_job()
        tasks = xyz_tasks(job, 0, FLEET, lambda page: page)
        self.assertEqual(len(tasks), 128)
        self.assertEqual(tasks[-1], (127, 0, LANES))
        tasks = xyz_tasks(job, FLEET-LANES, FLEET, lambda page: page)
        self.assertEqual(tasks, [(1249, 3999990000, 4000000000)])
        self.assertEqual(xyz_tasks(job, 2**32-1, LANES, None), [(job, 2**32-1, 2**32)])

    def test_xyz_pbit_intervals_and_rewind_on_hardware(self):
        # All rows must be returned even after Hilbert ordering, including
        # the upper boundary of the unsigned 32-bit nonce range.
        with Hyperspace() as hardware:
            for count in (32, 1, 17):
                tasks = []
                expected = []
                for i in range(count):
                    start = 2**32 - 2 if not i else 257*i
                    prefix = bytes([i])*76
                    tasks.append((Job(prefix, 0, 0, 2**256-1), start, start+2))
                    for n in range(start, start+2):
                        expected.append([i,n,hash256(prefix+struct.pack('<I',n))[::-1].hex()])
                output = hardware.batch(tasks)
                self.assertEqual(sorted(output['hits']),expected)
                self.assertEqual(output['pbitRows'],count)
                self.assertTrue(output['restored'])
        self.assertTrue(hardware.runtime.close()['scratch_cleaned'])

    def test_no_network_on_failed_hardware_check(self):
        with patch('backend.game_engine_mining_pool.socket.create_connection') as connect, \
                patch('backend.game_engine_mining_hyperspace.Hyperspace.__enter__',
                      side_effect=MiningError('WebGPU unavailable')):
            session = MiningSession()
            session.start(True,address(),3,True)
            session.thread.join(3)
            connect.assert_not_called()
            self.assertFalse(session.state['active'])
            self.assertEqual(session.state['total'],0)
            self.assertEqual(session.state['status'],'WebGPU unavailable')

    def test_core_genesis_vector(self):
        # Bitcoin Core src/kernel/chainparams.cpp, main network genesis header.
        root = bytes.fromhex('4a5e1e4baab89f3a32518a88c31bc87f618f76673e2cc77ab2127b7afdeda33b')
        prefix = struct.pack('<I32s32sII', 1, bytes(32), root[::-1], 1231006505, 0x1d00ffff)
        nonce = 2083236893
        digest = '000000000019d6689c085ae165831e934ff763ae46a2a6c172b3f1b60a8ce26f'
        self.assertEqual(scan(prefix, nonce, nonce + 1, DIFF_ONE),
                         (1, nonce, digest, digest, [(nonce, digest)]))
        self.assertEqual(scan(prefix, nonce, nonce+1, int(digest, 16)-1)[-1], [])

    def test_payout_scripts_and_invalid_checksum(self):
        self.assertEqual(payout_script(address()), b'\xa9\x14'+bytes(range(20))+b'\x87')
        self.assertEqual(payout_script(address(0)), b'\x76\xa9\x14'+bytes(range(20))+b'\x88\xac')
        from bech32 import encode
        self.assertEqual(payout_script(encode('bc', 0, list(range(20)))), b'\0\x14'+bytes(range(20)))
        with self.assertRaises(MiningError):
            payout_script(address()+'X')

    def test_address_must_be_only_solo_payee(self):
        _, _, left, right, *_ = notify()
        tx = bytes.fromhex(left+'00'*8+right)
        self.assertEqual(check_payout(tx, payout_script(address())), 900000)
        for data in (tx[:-2], tx+b'123', tx.replace(b'\xa9\x14', b'\xa9\x13')):
            with self.assertRaises(MiningError):
                check_payout(data, payout_script(address()))
        with self.assertRaises(MiningError):
            check_payout(tx, payout_script(address(0)))

    def test_stratum_order_difficulty_and_acknowledgements(self):
        pool = SoloPool(address())
        pool.sock = Mock()
        pool.receive(dict(id=1, result=[[], '01020304', 4]))
        pool.receive(dict(id=2, result=True))
        args = notify()
        pool.receive(dict(method='mining.notify', params=args))
        old = pool.job
        cb = bytes.fromhex(args[2]+'0102030400000000'+args[3])
        self.assertEqual(old.prefix[:8], bytes.fromhex('0000002003020100'))
        self.assertEqual(old.prefix[36:68], hash256(hash256(cb)+bytes.fromhex(args[4][0])))
        self.assertEqual(old.prefix[68:], bytes.fromhex('54769860cdab0217'))
        self.assertEqual(old.share, DIFF_ONE)
        pool.receive(dict(method='mining.set_difficulty', params=[2]))
        pool.receive(dict(method='mining.notify', params=args))
        self.assertIs(pool.job, old)
        pool.submit(old, 42)
        request = json.loads(pool.sock.sendall.call_args.args[0])
        self.assertEqual(request['params'], [address(), '1', '00000000', args[7], '0000002a'])
        self.assertEqual((pool.sent, pool.accepted), (1, 0))
        pool.receive(dict(id=request['id'], result=True))
        pool.receive(dict(id=request['id'], result=True))
        pool.submit(old, 43)
        pool.receive(dict(id=pool.request_id, result=False))
        self.assertEqual((pool.sent, pool.accepted, pool.rejected), (2, 1, 1))
        pool.receive(dict(method='mining.notify', params=['2']+args[1:]))
        self.assertEqual(pool.job.share, DIFF_ONE//2)
        with self.assertRaises(MiningError):
            pool.submit(old, 42)
        with self.assertRaises(MiningError):
            pool.receive(dict(method='client.reconnect'))

    def test_lanes_partition_two_rounds_and_tail(self):
        job = Job(local_job().prefix, 2**256-1, 1, 0)
        with Processors() as cpus:
            for start in (0, LANES, 2**32-7296):
                found = [n for row in cpus.batch(cpus.tasks(job, start)) for n, _ in row[-1]]
                self.assertEqual(found, list(range(start, min(start+LANES, 2**32))))

    def test_large_fleets_cover_every_lane_once_before_reuse(self):
        for cores in (1, 4, 16, 48):
            with patch('backend.game_engine_mining.os.cpu_count',return_value=cores):
                for profile in range(3):
                    lanes, workers = capacity(profile)
                    self.assertEqual(lanes, 10_000 * 10**profile)
                    self.assertLessEqual(workers, min(8, max(1, cores//2)))
                    cpus = Processors(profile)
                    cpus.workers = [Mock() for _ in range(workers)]
                    for proc in cpus.workers:
                        proc.stdout.readline.return_value = b'[]'
                    start = 0
                    while start < lanes:
                        cpus.batch(cpus.tasks(local_job(), start))
                        for proc in cpus.workers:
                            _, first, end, _ = json.loads(proc.stdin.write.call_args.args[0])
                            self.assertEqual(first, start)
                            self.assertTrue(0 < end-first <= LANES)
                            start = end
                    self.assertEqual(start, lanes)

    def test_five_trillion_lanes_use_one_job_and_unique_extranonces(self):
        self.assertEqual(capacity(3)[0], 5_000_000_000_000)
        self.assertEqual(lane_page(FLEET-1), (1249, 3_999_999_999))
        with self.assertRaises(ValueError):
            lane_page(FLEET)
        pool = SoloPool(address())
        pool.sock = Mock()
        pool.receive(dict(id=1, result=[[], '01020304', 4]))
        pool.receive(dict(id=2, result=True))
        pool.receive(dict(method='mining.notify', params=notify()))
        cpus = Processors(3)
        cpus.workers = [Mock() for _ in range(8)]
        tasks = [task for i in range(0, PAGES*LANES, 8*LANES)
                 for task in cpus.tasks(pool.job, i, pool.variant)]
        self.assertEqual(len({j.prefix for j, a, b in tasks[:PAGES]}), PAGES)
        self.assertEqual({j.name for j, a, b in tasks}, {pool.job.name})
        self.assertEqual(tasks[PAGES], (pool.job, LANES, LANES*2))
        tail = cpus.tasks(pool.job, FLEET-2*LANES, pool.variant)
        self.assertEqual(len(tail), 2)
        self.assertEqual(tail[-1][1:], (4_000_000_000-LANES,4_000_000_000))
        pool.submit(tail[-1][0], tail[-1][1])
        request = json.loads(pool.sock.sendall.call_args.args[0])
        self.assertEqual(request['params'][2], tail[-1][0].extra)

    def test_no_automatic_network_and_bounded_session(self):
        # The isolated renderer's control channel is loopback-only. Reject
        # any other address before attempting to open a socket.
        original = socket.create_connection
        def loopback(endpoint, *args, **kwargs):
            if endpoint[0] != '127.0.0.1':
                raise AssertionError('Unexpected external connection')
            return original(endpoint, *args, **kwargs)
        with patch('backend.game_engine_mining_pool.socket.create_connection', side_effect=loopback) as connect:
            session = MiningSession()
            self.assertFalse(session.poll()['active'])
            session.start(True, 'invalid')
            self.assertFalse(session.poll()['active'])
            connect.assert_not_called()
            with patch('backend.game_engine_mining.LEASE', .55):
                session.start(False)
                session.start(True, address())
                session.thread.join(22)
            self.assertFalse(session.state['active'])
            self.assertFalse(session.state['live'])
            self.assertTrue(all(c.args[0][0]=='127.0.0.1' for c in connect.call_args_list))
