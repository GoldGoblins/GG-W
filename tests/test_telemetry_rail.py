"""Exercise the real telemetry rail with public synthetic usage payloads."""
from __future__ import annotations

from contextlib import ExitStack
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PySide6.QtCore import QCoreApplication, QEvent, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtQuick import QQuickItem, QQuickWindow

from backend.test_artifact_budget import ArtifactBudget


RAIL_PATH = Path(__file__).resolve().parents[1] / "qml/components/TelemetryRail.qml"
GROK_USAGE = {
    "context_label": "grok-context", "session_total_label": "grok-total",
    "turn_label": "grok-turn", "weekly_percent": 27,
    "live_label": "900 tokens", "limit_reset_label": "grok-reset",
}
GPT_USAGE = {
    "context_label": "gpt-context", "session_total_label": "gpt-total",
    "turn_label": "gpt-turn", "limit_percent": 68.5,
    "live_label": "68.5%", "limit_reset_label": "gpt-reset",
}


class TelemetryRailTests(unittest.TestCase):
    # A proposed source can be tested in memory before a watched QML file is
    # changed. Normal regression runs always read the canonical source.
    qml_source = None

    @classmethod
    def setUpClass(cls):
        cls.resources = ExitStack()
        cls.addClassCleanup(cls.resources.close)
        temporary = cls.resources.enter_context(
            tempfile.TemporaryDirectory(prefix="gg-telemetry-rail-")
        )
        cls.budget = cls.resources.enter_context(ArtifactBudget(Path(temporary)))
        cls.resources.enter_context(patch.dict(os.environ, {
            "QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software",
            "QT_QUICK_CONTROLS_STYLE": "Basic", "QML_DISABLE_DISK_CACHE": "1",
            "TEMP": str(cls.budget.path), "TMP": str(cls.budget.path),
        }))
        cls.app = QGuiApplication.instance() or QGuiApplication([])

    def setUp(self):
        self.engine = QQmlEngine()
        self.warnings = []
        self.engine.warnings.connect(
            lambda rows: self.warnings.extend(row.toString() for row in rows)
        )
        self.component = QQmlComponent(self.engine)
        source = self.qml_source if self.qml_source is not None else RAIL_PATH.read_bytes()
        self.component.setData(source, QUrl.fromLocalFile(str(RAIL_PATH)))
        self.assertTrue(self.component.isReady(), [row.toString() for row in self.component.errors()])
        self.rail = self.component.create()
        self.assertIsNotNone(self.rail)
        self.window = QQuickWindow()
        self.window.setWidth(220)
        self.window.setHeight(900)
        self.rail.setParentItem(self.window.contentItem())
        self.rail.setWidth(220)
        self.rail.setHeight(900)
        self.rail.setProperty("grokWalletJson", json.dumps(GROK_USAGE))
        self.rail.setProperty("gptWalletJson", json.dumps(GPT_USAGE))
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.close()
        self.rail.deleteLater()
        self.window.deleteLater()
        self.app.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        self.component.deleteLater()
        self.engine.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        self.app.processEvents()
        self.budget.check_budget()
        self.assertFalse(self.warnings, self.warnings)

    def item(self, name):
        item = self.rail.findChild(QQuickItem, name)
        self.assertIsNotNone(item, name)
        return item

    def label(self, key):
        labels = [item for item in self.item("modelUsageFrame").findChildren(QQuickItem)
                  if item.property("colorKey") == key]
        self.assertEqual(len(labels), 1, key)
        return labels[0].property("text")

    def select(self, engine):
        self.assertTrue(self.rail.setProperty("engineTarget", engine))
        self.app.processEvents()

    def test_gpt_flow_switch_keeps_actual_model_usage_and_limit_visible(self):
        for engine in ("GPT_TUI", "FLOW_TUI", "GPT_TUI"):
            with self.subTest(engine=engine):
                self.select(engine)
                self.assertEqual(self.label("ui.TelemetryRail.1"), "GPTUI · READY")
                self.assertTrue(self.item("grokWallet").isVisible())
                self.assertEqual(self.label("ui.TelemetryRail.4"), "CTX  gpt-context")
                self.assertEqual(self.label("ui.TelemetryRail.5"), "ALL  gpt-total")
                self.assertEqual(self.label("ui.TelemetryRail.6"), "TURN gpt-turn")
                self.assertEqual(self.item("modelLimitLabel").property("text"), "LIMIT 69%")
                self.assertEqual(self.item("modelLimitReset").property("text"), "RESET gpt-reset")
                track, fill = self.item("modelLimitTrack"), self.item("modelLimitFill")
                self.assertTrue(track.isVisible() and fill.isVisible())
                self.assertGreater(track.width(), 0)
                self.assertAlmostEqual(fill.width() / track.width(), .685)

    def test_gpt_and_flow_parse_legacy_percentage_and_reset_labels(self):
        usage = dict(GPT_USAGE, live_label="37.5%", live_reset_label="legacy-reset")
        del usage["limit_percent"]
        del usage["limit_reset_label"]
        self.rail.setProperty("gptWalletJson", json.dumps(usage))
        for engine in ("GPT_TUI", "FLOW_TUI"):
            with self.subTest(engine=engine):
                self.select(engine)
                self.assertTrue(self.rail.property("limitKnown"))
                self.assertEqual(self.item("modelLimitLabel").property("text"), "LIMIT 38%")
                self.assertEqual(self.item("modelLimitReset").property("text"), "RESET legacy-reset")

    def test_flow_invalid_gpt_payload_does_not_show_grok_wallet(self):
        self.rail.setProperty("gptWalletJson", "{")
        self.select("FLOW_TUI")
        self.assertTrue(self.item("grokWallet").isVisible())
        self.assertEqual(self.label("ui.TelemetryRail.4"), "CTX  —")
        self.assertEqual(self.label("ui.TelemetryRail.5"), "ALL  —")
        self.assertEqual(self.label("ui.TelemetryRail.6"), "TURN —")
        self.assertFalse(self.rail.property("limitKnown"))
        self.assertEqual(self.item("modelLimitLabel").property("text"), "LIMIT —")

    def test_gpt_and_flow_keep_invalid_limits_unknown(self):
        for value in (None, -1, 101):
            self.rail.setProperty("gptWalletJson", json.dumps(dict(GPT_USAGE, limit_percent=value)))
            for engine in ("GPT_TUI", "FLOW_TUI"):
                with self.subTest(engine=engine, value=value):
                    self.select(engine)
                    self.assertFalse(self.rail.property("limitKnown"))
                    self.assertEqual(self.item("modelLimitLabel").property("text"), "LIMIT —")

    def test_other_engines_keep_model_names_wallet_source_and_visibility(self):
        self.select("GROK_TUI")
        self.assertEqual(self.label("ui.TelemetryRail.1"), "GROK TUI · READY")
        self.assertTrue(self.item("grokWallet").isVisible())
        self.assertEqual(self.label("ui.TelemetryRail.4"), "CTX  grok-context")
        self.assertEqual(self.item("modelLimitLabel").property("text"), "LIMIT 27%")
        self.assertEqual(self.item("modelLimitReset").property("text"), "RESET grok-reset")
        for engine, title in (("GROK_WORKER", "GROK WORKER"), ("LOCAL_QWEN", "LOCAL QWEN")):
            with self.subTest(engine=engine):
                self.select(engine)
                self.assertEqual(self.label("ui.TelemetryRail.1"), title + " · READY")
                self.assertFalse(self.item("grokWallet").isVisible())


if __name__ == "__main__":
    unittest.main()
