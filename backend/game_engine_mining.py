"""A bounded Logiklabb session. Only an explicit native UI action starts work."""
from __future__ import annotations

import json
import os
from pathlib import Path
import ssl
import struct
import subprocess
import sys
import threading
import time

from backend.game_engine_mining_pool import DirectPool, Job, MiningError, SoloPool, compact_target, hash256
from backend.game_engine_mining_hyperspace import ATTEMPTS_PER_LANE, VIRTUAL_LANES, virtual_work
from backend.game_engine_mining_worker import LANES
from backend.platform_process import background_options

DURATION = 120
LEASE = 5
WORKER = Path(__file__).with_name('game_engine_mining_worker.py')
ONE_SESSION = threading.Lock()
PAGES = 1250
FLEET = VIRTUAL_LANES
PROFILES = ((LANES, 2), (10 * LANES, 4), (100 * LANES, 8), (FLEET, 8))


def capacity(profile):
    lanes, limit = PROFILES[profile]
    return lanes, min(limit, max(1, (os.cpu_count() or 1) // 2))


def lane_page(index):
    """Interleave all pages in chunks of 10,000, covering [0, FLEET) exactly."""
    if not 0 <= index < FLEET:
        raise ValueError('Lane outside the active fleet')
    cycle, slot = divmod(index, LANES)
    turn, page = divmod(cycle, PAGES)
    return page, turn * LANES + slot


def local_job(height=1, previous=bytes(32)):
    """Synthetic linked 80-byte headers, deliberately separate from BTC."""
    bits = 0x1e0fffff
    marker = hash256(b'GG Logiklabb local' + struct.pack('<Q', height))
    prefix = struct.pack('<I32s32sII', 0x20000000, previous, marker, int(time.time()), bits)
    return Job(prefix, compact_target(bits), height, 0)


class Processors:
    """Offline CPU reference for regression tests only."""
    def __init__(self, profile=0):
        self.workers = []
        self.lanes, self.limit = capacity(profile)

    def __enter__(self):
        try:
            for _ in range(self.limit):
                self.workers.append(subprocess.Popen(
                    [sys.executable, '-I', '-B', '-S', '-u', str(WORKER)],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    **background_options()))
            return self
        except BaseException:
            self.close()
            raise

    def close(self):
        for proc in self.workers:
            proc.stdin.close()
            try:
                proc.wait(timeout=.5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
            proc.stdout.close()

    def __exit__(self, *exc):
        self.close()

    def tasks(self, job, start, variant=None):
        if self.lanes == FLEET:
            tasks = []
            for index in range(start, min(FLEET, start+LANES*len(self.workers)), LANES):
                page, nonce = lane_page(index)
                tasks.append((variant(page), nonce, nonce + LANES))
            return tasks
        # Split the last partial round too. Do not wrap a 32-bit nonce.
        # A large fleet is scheduled in slices so a fresh job or stop request
        # need not wait for a million attempts. Finish one lane cycle at a time.
        end = min(start + LANES*len(self.workers), start + self.lanes - start%self.lanes, 2**32)
        count = min(len(self.workers), end - start)
        return [(job, start + (end-start)*i//count, start + (end-start)*(i+1)//count)
                for i in range(count)]

    def batch(self, tasks):
        for proc, (job, a, b) in zip(self.workers, tasks):
            request = [job.prefix.hex(), a, b, max(job.share, job.target)]
            proc.stdin.write(json.dumps(request).encode() + b'\n')
            proc.stdin.flush()
        return [json.loads(p.stdout.readline(1024*1024)) for p in self.workers[:len(tasks)]]


def xyz_tasks(job, start, lanes, variant):
    """Populate at most 128 XYZ rows, without wrapping a nonce or changing jobs."""
    if lanes == FLEET:
        tasks = []
        for index in range(start, min(FLEET, start + 128*LANES), LANES):
            page, first = lane_page(index)
            tasks.append((variant(page), first, first + LANES))
        return tasks
    end = min(start + min(lanes, 128*LANES), 2**32)
    return [(job, i, min(i + LANES, end)) for i in range(start, end, LANES)]


class MiningSession:
    def __init__(self):
        self.stop_event = threading.Event()
        self.thread = None
        self.state = dict(active=False, status='Redo', lanes=LANES)
        self.lease = 0

    def start(self, live, address='', profile=0, shared=False):
        if self.state['active'] or (shared and not live):
            return
        if type(profile) is not int or profile not in range(len(PROFILES)):
            return
        lanes = PROFILES[profile][0]
        try:
            pool = (DirectPool if shared else SoloPool)(address.strip()) if live else None
        except MiningError as exc:
            self.state = dict(active=False, live=live, status=str(exc), lanes=lanes)
            return
        if not ONE_SESSION.acquire(blocking=False):
            self.state = dict(active=False, status='Ett annat pass körs redan.', lanes=lanes)
            return
        self.stop_event.clear()
        self.lease = time.monotonic() + LEASE
        self.state = dict(active=True, live=live, shared=shared, lanes=lanes,
                          status='Startar Aquarius · WebGPU', batches=0, xyzBytes=0, pbitRows=0,
                          total=0, completedLanes=0, packetBytes=0, rate=0, seconds=DURATION, blocks=0, candidates=0,
                          sent=0, accepted=0, rejected=0, jobs=0)
        # Allow the bounded worker to close its owned GPU page on application exit.
        self.thread = threading.Thread(target=self._run, args=(pool,), daemon=False, name='Logiklabb PoW')
        try:
            self.thread.start()
        except RuntimeError:
            ONE_SESSION.release()
            self.state = dict(active=False, status='Kunde inte starta WebGPU.', lanes=lanes)

    def poll(self):
        self.lease = time.monotonic() + LEASE
        return self.state.copy()

    def stop(self):
        self.stop_event.set()

    def _run(self, pool):
        deadline = time.monotonic() + 30

        def stopped():
            return self.stop_event.is_set() or time.monotonic() >= min(self.lease, deadline)

        status = 'Stoppat'
        try:
            from backend.game_engine_mining_hyperspace import Hyperspace
            with Hyperspace() as computer:
                if stopped():
                    return
                self.state = dict(self.state, vendor=computer.vendor,
                                  status='Ansluter · '+pool.label if pool else 'Lokalt prov')
                start = time.monotonic()
                deadline = start + DURATION
                if pool:
                    pool.connect(stopped)
                    self.state = dict(self.state, status='Väntar på jobb')
                self._mine(pool, computer, stopped, deadline)
                elapsed = time.monotonic()-start
                self.state = dict(self.state, elapsed=round(elapsed, 3),
                                  average=round(self.state['total']/max(elapsed,.001)))
                if self.state['candidates']:
                    status = 'Blockkandidat skickad. Inväntar kedjebekräftelse.'
                elif elapsed >= DURATION:
                    status = 'Passet avslutat'
        except MiningError as exc:
            status = str(exc)
        except ssl.SSLError:
            status = 'TLS-kontrollen misslyckades.'
        except OSError:
            status = 'Pool eller WebGPU ej tillgänglig.' if pool else 'WebGPU ej tillgänglig.'
        except Exception:
            # Never include peer frames, identifiers or process arguments in errors.
            status = ('Felaktigt svar. Passet stoppat.' if self.state.get('vendor')
                      else 'WebGPU kunde inte starta. Kontrollera grafikkortet.')
        finally:
            if pool:
                self.state = dict(self.state, sent=pool.sent, accepted=pool.accepted, rejected=pool.rejected)
                try:
                    pool.close()
                except OSError:
                    pass
            ONE_SESSION.release()
            self.state = dict(self.state, active=False, status=status, seconds=0)

    def _mine(self, pool, computer, stopped, deadline):
        job = None
        local = None if pool else local_job()
        data = self.state.copy()
        sample = None
        marker = 0
        lanes = data['lanes']
        large = lanes == FLEET

        def variant(page):
            if pool:
                return pool.variant(page, sequential=True)
            prefix = job.prefix
            root = hash256(prefix[36:68]+struct.pack('<I', page))
            return Job(prefix[:36]+root+prefix[68:], job.target, job.height, 0)

        while not stopped():
            next_job = pool.poll() if pool else local
            if not next_job or stopped():
                continue
            if next_job is not job:
                job = next_job
                start = data['completedLanes'] % FLEET if large else 0
                data.update(height=job.height, jobs=data['jobs']+1,
                            status=pool.label if pool else 'Lokalt prov')
                if pool:
                    data['difficulty'] = float(pool.diff)
            if sample is None:
                sample = time.monotonic()
            if large:
                page, first, count = virtual_work(start)
                work = variant(page)
                if stopped():
                    return
                tasks = [(work, first, first+count)]
                result = computer.packet(work, start, count)
                data['completedLanes'] += result['total'] // ATTEMPTS_PER_LANE
                data['packetBytes'] = result['uploadBytes'] + result['readbackBytes']
            else:
                tasks = xyz_tasks(job, start, lanes, variant)
                result = computer.batch(tasks)
            data.update(total=data['total'] + result['total'], nonce=result['nonce'],
                        pbitRows=data['pbitRows'] + result['pbitRows'],
                        digest=result['digest'], batches=computer.passes,
                        xyzBytes=result['xyzBytes'], restored=result['restored'])
            for row, hit, found in result['hits']:
                work, first, end = tasks[row]
                value = int(found, 16)
                if (not first <= hit < end or value > max(work.target, work.share)
                        or hash256(work.prefix + struct.pack('<I', hit))[::-1].hex() != found):
                    raise MiningError("WebGPU-resultatet kunde inte verifieras.")
                lane = start + (hit - first) // ATTEMPTS_PER_LANE if large else hit % lanes
                if pool:
                    if stopped():
                        break
                    pool.submit(work, hit)
                    if value <= work.target:
                        data.update(candidates=data['candidates']+1, last=found, winner=lane)
                        self.state = data.copy()
                        # A reply to mining.submit acknowledges work, not chain acceptance.
                        until = time.monotonic()+3
                        while pool.pending and not stopped() and time.monotonic()<until:
                            pool.poll()
                            self.stop_event.wait(.04)
                        return
                elif local is job:
                    data.update(blocks=data['blocks']+1, last=found, winner=lane)
                    local = local_job(job.height+1, bytes.fromhex(found)[::-1])
            start += result['total'] // ATTEMPTS_PER_LANE if large else result['total']
            if pool:
                data.update(sent=pool.sent, accepted=pool.accepted, rejected=pool.rejected)
            if start == (FLEET if large else 2**32):
                if pool:
                    pool.advance()
                elif local is job:
                    raise MiningError("Lokalt nonce-intervall slut.")
            now = time.monotonic()
            if now - sample >= .5:
                data['rate'] = round((data['total'] - marker) / (now - sample))
                marker, sample = data['total'], now
            data['seconds'] = max(0, int(deadline - now + .999))
            self.state = data.copy()
            self.stop_event.wait(min(.004, max(0,deadline-now)))
