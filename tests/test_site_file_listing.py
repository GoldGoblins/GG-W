"""SITE scans must not block Qt, publish stale results, or outlive their owner."""
from __future__ import annotations

import json
import threading
import time
import unittest

from backend.site_jobs import SiteFileListing


class SiteFileListingTests(unittest.TestCase):
    def test_requests_coalesce_and_only_latest_result_is_published(self):
        entered, release, ready = threading.Event(), threading.Event(), threading.Event()
        calls, replies, active = [], [], []

        def load():
            calls.append(threading.get_ident())
            active.append(1)
            self.assertEqual(len(active), 1)
            if len(calls) == 1:
                entered.set()
                self.assertTrue(release.wait(3))
            active.pop()
            return json.dumps([{'path': 'new.php' if len(calls) > 1 else 'old.php'}])

        def receive(payload):
            replies.append(json.loads(payload))
            ready.set()

        listing = SiteFileListing(receive, load=load)
        try:
            self.assertEqual(listing.request(), 1)
            self.assertTrue(entered.wait(2))
            self.assertEqual(listing.snapshot(), '[]')
            for _ in range(5):
                last = listing.request()
            self.assertFalse(ready.is_set())
            release.set()
            self.assertTrue(ready.wait(3))
            self.assertEqual(len(calls), 2)
            self.assertEqual(len(replies), 1)
            self.assertEqual(replies[0]['revision'], last)
            self.assertEqual(json.loads(listing.snapshot())[0]['path'], 'new.php')
            self.assertTrue(all(t != threading.get_ident() for t in calls))
        finally:
            listing.close()
            release.set()

    def test_scan_error_keeps_last_good_snapshot(self):
        ready = threading.Event()
        replies = []
        calls = []

        def load():
            calls.append(1)
            if len(calls) > 1:
                raise PermissionError('synthetic unavailable directory')
            return '[{"path":"index.php"}]'

        def receive(payload):
            replies.append(json.loads(payload))
            ready.set()

        listing = SiteFileListing(receive, load=load)
        try:
            listing.request()
            self.assertTrue(ready.wait(2))
            previous = listing.snapshot()
            ready.clear()
            listing.request()
            self.assertTrue(ready.wait(2))
            self.assertEqual(replies[-1]['state'], 'ERROR')
            self.assertEqual(listing.snapshot(), previous)
        finally:
            listing.close()

    def test_closed_owner_discards_pending_result(self):
        entered, release, returned, delivered = (threading.Event() for _ in range(4))

        def load():
            entered.set()
            release.wait(3)
            returned.set()
            return '[]'

        listing = SiteFileListing(lambda _: delivered.set(), load=load)
        try:
            revision = listing.request()
            self.assertTrue(entered.wait(2))
            listing.close()
            self.assertEqual(listing.request(), revision)
            release.set()
            self.assertTrue(returned.wait(2))
            self.assertFalse(delivered.wait(.05))
        finally:
            listing.close()
            release.set()

    def test_qt_heartbeat_continues_during_delayed_scan(self):
        from PySide6.QtCore import QCoreApplication, QObject, QTimer, Signal, Slot
        from backend.chat_surface_host import ChatSurfaceHost

        app = QCoreApplication.instance() or QCoreApplication([])
        entered, release = threading.Event(), threading.Event()
        ticks, replies, receiving_threads = [], [], []

        def load():
            entered.set()
            if not release.wait(3):
                raise TimeoutError('synthetic stalled scan')
            return '[{"path":"index.php","bytes":"10"}]'

        class Bridge(QObject):
            siteFilesReady = Signal(str)
            _site_file_listing = ChatSurfaceHost._site_file_listing
            listSiteFiles = ChatSurfaceHost.listSiteFiles
            requestSiteFileList = ChatSurfaceHost.requestSiteFileList

            @Slot(str)
            def receive(self, payload):
                replies.append(json.loads(payload))
                receiving_threads.append(threading.get_ident())

        bridge = Bridge()
        bridge._site_listing = SiteFileListing(bridge.siteFilesReady.emit, load=load)
        bridge.siteFilesReady.connect(bridge.receive)
        timer = QTimer()
        timer.setInterval(10)
        timer.timeout.connect(lambda: ticks.append(time.monotonic()))
        timer.start()
        try:
            revision = bridge.requestSiteFileList()
            self.assertTrue(entered.wait(2))
            self.assertEqual(bridge.listSiteFiles(), '[]')
            QTimer.singleShot(200, release.set)
            until = time.monotonic() + 3
            while not replies and time.monotonic() < until:
                app.processEvents()
                time.sleep(.001)
            self.assertTrue(replies)
            self.assertEqual(replies[0]['revision'], revision)
            self.assertGreaterEqual(len(ticks), 10)
            self.assertEqual(receiving_threads, [threading.get_ident()])
            self.assertEqual(json.loads(bridge.listSiteFiles())[0]['path'], 'index.php')
        finally:
            timer.stop()
            bridge._site_listing.close()
            release.set()


if __name__ == '__main__':
    unittest.main()
