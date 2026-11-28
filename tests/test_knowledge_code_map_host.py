"""The visible host uses its bounded worker and emits real import counts."""
import json
import os
from pathlib import Path
import tempfile
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from backend.knowledge_host import KnowledgeHost


class KnowledgeCodeMapHostTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_worker_completes_and_reuses_import_finished_shape(self):
        with tempfile.TemporaryDirectory(prefix="gg-code-map-host-") as raw:
            base = Path(raw)
            source = base / "component.py"
            source.write_text("def turbine():\n    return 3\n", encoding="utf-8")
            host = KnowledgeHost(root=base / "state")
            payloads = []
            host.importFinished.connect(lambda s: payloads.append(json.loads(s)))
            try:
                self.assertFalse(host.code_map(None))
                self.assertTrue(host.code_map(str(source)))
                deadline = time.monotonic() + 5
                while not payloads and time.monotonic() < deadline:
                    self.app.processEvents()
                    time.sleep(0.01)
                self.assertTrue(payloads, "Code map worker did not complete")
                result = payloads[0]
                self.assertEqual(result["status"], "CODE_MAP_IMPORTED", result)
                self.assertEqual(result["imported"], 1)
                self.assertEqual(result["errors"], 0)
                self.assertEqual(result["counts"]["files"], 1)
                self.assertEqual(len(result["results"]), 1)
                host.shutdown()
                self.assertFalse(host.code_map(str(source)))
            finally:
                host.shutdown()
                host.deleteLater()
                self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
