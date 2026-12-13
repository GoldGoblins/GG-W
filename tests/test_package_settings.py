"""Real Qt Settings chain, clicks, native package metadata and late results."""
import copy
from contextlib import ExitStack
import json
import os
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

from backend.test_artifact_budget import ArtifactBudget

from PySide6.QtCore import QCoreApplication, QEvent, QObject, QPoint, QPointF, QTimer, QUrl, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlComponent, QQmlEngine, QQmlExpression, qmlContext
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QSignalSpy, QTest

PROJECT = next(path for path in Path(__file__).resolve().parents
               if (path / "backend").is_dir())


class PackagesUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.resources = ExitStack(); cls.addClassCleanup(cls.resources.close)
        outer = cls.resources.enter_context(tempfile.TemporaryDirectory(prefix="gg-package-settings-case-"))
        cls.budget = cls.resources.enter_context(ArtifactBudget(Path(outer)))
        cls.resources.enter_context(patch.dict(os.environ, {
            "QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software",
            "QT_QUICK_CONTROLS_STYLE": "Basic", "QML_DISABLE_DISK_CACHE": "1",
            "TEMP": str(cls.budget.path), "TMP": str(cls.budget.path)}))
        cls.app = QGuiApplication.instance() or QGuiApplication([])

    def setUp(self):
        self.components = Path(os.environ.get("GG_PACKAGE_UI_COMPONENTS", PROJECT / "qml/components"))
        main = Path(os.environ.get("GG_PACKAGE_UI_MAIN", PROJECT / "qml/Main.qml")).read_text(encoding="utf-8")
        self.engine = QQmlEngine(); self.warnings = []
        self.engine.warnings.connect(lambda rows: self.warnings.extend(row.toString() for row in rows))
        self.component = QQmlComponent(self.engine)
        properties = "\n".join(re.findall(r'(?m)^    property string (?:packagesJson|packageResultJson):[^\n]+', main))
        signals = "\n".join(re.findall(r'(?m)^    signal (?:packagesRefreshRequested|packagePreflightRequested)\([^\n]+', main))
        bindings = "\n".join(re.findall(r'(?m)^        (?:packagesJson|packageResultJson):[^\n]+', main))
        actual_handlers = re.findall(r'(?m)^        on(?:PackagesRefreshRequested|PackagePreflightRequested):[^\n]+', main)
        # Host callbacks are covered by the independent Main integration suite.
        # This neutral parent verifies the complete real popup/surface/module chain.
        handlers = "onPackagesRefreshRequested:root.packagesRefreshRequested()\n" \
                   "onPackagePreflightRequested:function(refJson){root.packagePreflightRequested(refJson)}"
        self.assertEqual(len(properties.splitlines()), 2); self.assertEqual(len(signals.splitlines()), 2)
        self.assertEqual(len(bindings.splitlines()), 2); self.assertEqual(len(actual_handlers), 2)
        fixture = '''import QtQuick
import COMPONENTS
Window {
 id:root;width:1100;height:800;visible:true
 property var surfaceHost:null
 property string workbenchExtensionsJson:"[]"
 PROPERTIES
 SIGNALS
 SettingsPopup {
  id:popup;objectName:"ownedSettingsPopup";visible:false;page:"EXTENSIONS";width:1000;height:750
  extensionsJson:root.workbenchExtensionsJson
  BINDINGS
  HANDLERS
 }
}'''.replace("COMPONENTS", json.dumps(self.components.as_uri())).replace("PROPERTIES", properties).replace("SIGNALS", signals).replace("BINDINGS", bindings).replace("HANDLERS", handlers)
        self.component.setData(fixture.encode(), QUrl())
        self.assertTrue(self.component.isReady(), [e.toString() for e in self.component.errors()])
        self.window = self.component.create(); self.assertIsNotNone(self.window)
        self.popup = self.window.findChild(QQuickItem, "ownedSettingsPopup")
        self.refresh = QSignalSpy(self.window.packagesRefreshRequested)
        self.preflight = QSignalSpy(self.window.packagePreflightRequested)
        self.toggles = QSignalSpy(self.popup.extensionEnabledChangedByUser)
        self.builtin = {"id": "gg.surface.web", "name": "Web", "version": "1.0.0", "enabled": True,
                        "required": False, "description": "Original builtin", "commands": [], "views": [], "settings": []}
        self.packages = [self.package("private-package-a", "Shared A", "SKILL", "a" * 64),
                         self.package("private-package-b", "Shared B", "GG_PROFILE", "b" * 64)]
        self.window.setProperty("workbenchExtensionsJson", json.dumps([self.builtin]))
        self.window.setProperty("packagesJson", json.dumps(self.packages))
        self.app.processEvents()

    def tearDown(self):
        self.window.setVisible(False); self.window.deleteLater(); self.component.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.engine.deleteLater(); QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()
        self.budget.check_budget()

    def package(self, identity, name, format_name, revision):
        return {"id": identity, "source_revision": revision, "name": name, "format": format_name,
                "provider": "GG", "task": "Owned task", "version": {"declared": "2.0.0", "loaded": None},
                "supported_engines": ["GPT_TUI"], "stages": {}, "findings": [], "enabled": True, "required": True}

    def open(self):
        self.popup.setVisible(True); QTest.qWait(35)
        self.module = self.popup.findChild(QQuickItem, "settingsExtensionsModule")
        self.assertIsNotNone(self.module, self.warnings)
        self.assertFalse(self.warnings, self.warnings)

    def js(self, expression, item=None):
        item = item or self.module
        call = QQmlExpression(qmlContext(item), item, expression); value = call.evaluate()
        self.assertFalse(call.hasError(), call.error().toString())
        if isinstance(value, tuple): value = value[0]
        return value.toVariant() if hasattr(value, "toVariant") else value

    def children(self, name):
        return [item for item in self.visual_items(self.module) if item.objectName() == name]

    def visual_items(self, parent):
        result = []; pending = list(parent.childItems())
        while pending:
            item = pending.pop(0); result.append(item); pending.extend(item.childItems())
        return result

    def click(self, item):
        point = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
        QTest.mouseClick(self.window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         QPoint(round(point.x()), round(point.y())))
        self.app.processEvents()

    def result(self, package, path="missing.txt", status="MISSING"):
        return {"reference": {"id": package["id"], "source_revision": package["source_revision"]},
                "package_id": package["id"], "source_revision": package["source_revision"],
                "resources": [{"path": path, "status": status, "source_sha256": "f" * 64}],
                "omissions": [], "integration": "UNKNOWN", "status": "INCOMPLETE", "authority": "NONE"}

    def test_component_owner_requirements_and_unknowns_use_existing_plain_tooltip_and_search(self):
        self.packages[0].update(publisher='Community studio', maintainer='Owned team',
            maintenance='Upstream active', requirements=['Declared local SDK'],
            version_requirements=['Python >=3.11'])
        self.window.setProperty('packagesJson', json.dumps(self.packages)); self.open()
        tooltip = self.js('packageTooltip(packageRows()[0])')
        for text in ('Community studio', 'Owned team', 'Upstream active', 'Declared local SDK', 'Python >=3.11'):
            self.assertIn(text, tooltip)
            self.js('searchText=' + json.dumps(text))
            self.assertEqual([row['id'] for row in self.js('filteredRows()')], [self.packages[0]['id']])
        self.assertIn('Deklarerad utgivare: okänd', self.js('packageTooltip(packageRows()[1])'))
        self.assertIn('integration: oprövad', tooltip)

    def test_builtin_component_metadata_is_reachable_by_actual_hover(self):
        self.builtin.update(publisher='GoldGoblins', maintainer='GG team', maintenance='Bundled app code')
        self.window.setProperty('workbenchExtensionsJson', json.dumps([self.builtin])); self.open()
        row = self.children('settingsContributionRow')[0]
        point = row.mapToScene(QPointF(15, row.height()/2))
        QTest.mouseMove(self.window, QPoint(round(point.x()), round(point.y())))
        QTest.qWait(550)
        tooltip = row.findChild(QObject, 'settingsPackageTooltip')
        self.assertTrue(tooltip.property('visible'))
        self.assertIn('Deklarerad utgivare: GoldGoblins', tooltip.property('text'))
        self.assertEqual(self.js('Number(contentItem.textFormat)', tooltip), 0)

    def test_hidden_popup_does_no_io_and_actual_refresh_signal_traverses_main_chain(self):
        self.assertEqual(self.refresh.count(), 0); self.assertEqual(self.preflight.count(), 0)
        loader = self.popup.findChild(QQuickItem, "settingsPopupSurfaceLoader")
        self.assertIsNone(loader.property("item"))
        self.open()
        self.assertEqual(self.refresh.count(), 0, "Opening the component itself performed package IO")
        self.click(self.module.findChild(QQuickItem, "settingsPackagesRefreshButton"))
        self.assertEqual(self.refresh.count(), 1)
        self.assertEqual(self.js("enabledCount()"), 1)
        self.assertEqual(self.js("rows().length"), 1)
        self.assertEqual(len(self.children("settingsPackageRow")), 2)

    def test_real_package_clicks_never_toggle_even_with_builtin_like_input_fields(self):
        self.open(); buttons = self.children("settingsPackagePreflightButton")
        self.assertEqual(len(buttons), 2)
        self.assertTrue(all(button.property("text") == "F\u00d6RKONTROLL" for button in buttons))
        self.assertTrue(all(not button.property("checkable") and not button.property("checked") for button in buttons))
        self.click(buttons[0])
        self.assertEqual(self.preflight.count(), 1)
        self.assertEqual(json.loads(self.preflight.at(0)[0]), {"id": self.packages[0]["id"], "source_revision": self.packages[0]["source_revision"]})
        self.assertEqual(self.toggles.count(), 0)
        self.click(self.children("settingsContributionToggleButton")[0])
        self.assertEqual(self.toggles.count(), 1); self.assertEqual(self.toggles.at(0), ["gg.surface.web", False])

    def test_actual_filter_keeps_native_profile_metadata_and_query_across_late_catalog(self):
        self.open(); field = self.module.findChild(QQuickItem, "settingsExtensionSearch")
        field.forceActiveFocus()
        for character in "gg_profile":
            QTest.keyClick(self.window, Qt.Key.Key_Underscore if character == "_" else Qt.Key(ord(character.upper())))
        self.app.processEvents()
        self.assertEqual(field.property("text"), "gg_profile")
        self.assertEqual(self.js("filteredRows().length"), 1)
        self.assertEqual(self.js("filteredRows()[0].name"), "Shared B")
        self.window.setProperty("packagesJson", json.dumps(list(reversed(self.packages))))
        self.app.processEvents()
        self.assertEqual(field.property("text"), "gg_profile")
        titles = [item.property("text") for item in self.children("settingsExtensionTitle")]
        self.assertIn("Shared B  \u00b7  2.0.0", titles)
        self.assertNotIn("[object Object]", " ".join(titles))

    def test_late_result_and_reordered_catalog_preserve_selected_package(self):
        self.open(); buttons = self.children("settingsPackagePreflightButton")
        self.click(buttons[0]); self.click(buttons[1])
        QTimer.singleShot(0, lambda: self.window.setProperty("packagesJson", json.dumps(list(reversed(self.packages)))))
        QTimer.singleShot(0, lambda: self.window.setProperty("packageResultJson", json.dumps(self.result(self.packages[0], "older-a.txt"))))
        QTest.qWait(15)
        selected = json.loads(self.module.property("inspectedPackageRefJson"))
        self.assertEqual(selected["id"], self.packages[1]["id"])
        summary = self.js("packageSummary(packageRows()[0])")
        self.assertIn("v\u00e4ntar", summary); self.assertNotIn("older-a.txt", summary)
        self.window.setProperty("packageResultJson", json.dumps(self.result(self.packages[1], "current-b.txt")))
        self.app.processEvents()
        self.assertEqual(self.js("packageSummary(packageRows()[0])"), "current-b.txt: saknas")

    def test_stale_same_id_revision_is_explicit_and_never_labels_old_resources_current(self):
        self.open(); self.click(self.children("settingsPackagePreflightButton")[0])
        self.window.setProperty("packageResultJson", json.dumps(self.result(self.packages[0], "old-resource.txt")))
        revised = copy.deepcopy(self.packages); revised[0]["source_revision"] = "c" * 64
        self.window.setProperty("packagesJson", json.dumps(revised)); self.app.processEvents()
        summary = self.js("packageSummary(packageRows()[0])")
        self.assertIn("Inaktuell", summary)
        self.assertNotIn("old-resource.txt", self.js("packageTooltip(packageRows()[0])"))

    def test_context_clear_removes_ghost_selection_but_keeps_query(self):
        self.open(); self.click(self.children("settingsPackagePreflightButton")[0])
        self.module.setProperty("searchText", "Shared")
        self.window.setProperty("packagesJson", "[]")
        self.window.setProperty("packageResultJson", "{}")
        self.app.processEvents()
        self.assertEqual(json.loads(self.module.property("inspectedPackageRefJson")), {})
        self.window.setProperty("packagesJson", json.dumps(self.packages)); self.app.processEvents()
        self.assertEqual(self.module.property("searchText"), "Shared")
        summary = self.js("packageSummary(packageRows()[0])")
        self.assertNotIn("v\u00e4ntar", summary)
        self.assertEqual(self.preflight.count(), 1)

    def test_display_removes_actual_unicode_controls_without_changing_raw_paths_or_revisions(self):
        self.packages[0]["name"] = "Svenska \u00c5\u00e4\u00f6 \U0001f34d\u009b\u202e\u200b\u2066\ufeff\U0001d173"
        raw_path = "owned\u202e-resource.txt"
        self.packages[0]["declared_resources"] = [{"path": raw_path, "status": "UNKNOWN"}]
        self.window.setProperty("packagesJson", json.dumps(self.packages)); self.open()
        text = self.children("settingsExtensionTitle")[1].property("text")
        # Locate by content instead of assuming builtin/package visual traversal order.
        text = next(item.property("text") for item in self.children("settingsExtensionTitle")
                    if "Svenska" in item.property("text"))
        for control in ["\u009b", "\u202e", "\u200b", "\u2066", "\ufeff", "\U0001d173"]:
            self.assertNotIn(control, text)
        self.assertIn("\u00c5\u00e4\u00f6 \U0001f34d", text)
        self.assertEqual(self.js("packageRows()[0].declared_resources[0].path"), raw_path)
        self.click(self.children("settingsPackagePreflightButton")[0])
        self.assertEqual(json.loads(self.preflight.at(0)[0])["source_revision"], self.packages[0]["source_revision"])

    def test_declared_course_management_and_all_origins_are_searchable_plain_metadata(self):
        self.packages[0].update(artifact_kind="SDK", content_kind="COURSE", management="LOCAL_VARIANT",
            management_provenance="CALLER_DECLARED", origins=[
                {"kind": "DECLARED_URL", "value": "https://example.test/first", "provenance": "DECLARATION"},
                {"kind": "DECLARED_URL", "value": "https://example.test/second", "provenance": "DECLARATION"}])
        self.window.setProperty("packagesJson", json.dumps(self.packages)); self.open()
        for query in ["COURSE", "SDK", "LOCAL_VARIANT", "example.test/second"]:
            self.module.setProperty("searchText", query); self.app.processEvents()
            self.assertEqual(self.js("filteredRows().length"), 1, query)
        tooltip = self.js("packageTooltip(packageRows()[0])")
        for value in ["COURSE", "SDK", "CALLER_DECLARED", "https://example.test/first", "https://example.test/second"]:
            self.assertIn(value, tooltip)
        self.assertIn("opr\u00f6v", tooltip)

    def test_four_package_stages_are_separate_and_never_imply_engine_readiness(self):
        row=self.packages[0]
        row['stages']={'installation':{'status':'UNKNOWN'},
            'discovery':{'status':'CATALOG_DETECTED','engine_verified':False},
            'loading':{'status':'UNKNOWN'},'integration':{'status':'UNKNOWN'}}
        self.window.setProperty('packagesJson',json.dumps(self.packages));self.open()
        tooltip=self.js('packageTooltip(packageRows()[0])')
        for text in ('Installation: oprövad','Upptäckt: lokal katalog','Laddning: oprövad','Fungerande integration: oprövad'):
            self.assertIn(text,tooltip)
        self.assertIn('motorns upptäckt är oprövad',tooltip)
        row['stages']['integration']['status']='POLICY_BLOCKED'
        self.window.setProperty('packagesJson',json.dumps(self.packages));self.app.processEvents()
        self.assertIn('Fungerande integration: blockerad av deklarerad motorpolicy',
                      self.js('packageTooltip(packageRows()[0])'))

    def test_package_tooltip_is_plain_text_with_unchanged_basic_style(self):
        self.packages[0]["name"] = '<b>Owned</b>'
        self.window.setProperty("packagesJson", json.dumps(self.packages)); self.open()
        row = self.children("settingsPackageRow")[0]
        tooltip = row.findChild(QObject, "settingsPackageTooltip")
        self.assertIsNotNone(tooltip)
        tooltip.setProperty("visible", True); QTest.qWait(20)
        self.assertEqual(self.js("Number(contentItem.textFormat)", tooltip), 0)
        self.assertIn("<b>Owned</b>", self.js("contentItem.text", tooltip))
        self.assertFalse(self.js("modal || dim", tooltip))
        # Only the content text format changes; Basic style remains inherited.
        basic_component = QQmlComponent(self.engine)
        basic_component.setData(b'import QtQuick\nimport QtQuick.Controls\nToolTip { text:"Owned" }', QUrl())
        basic = basic_component.create(); self.assertIsNotNone(basic)
        for property_name in ["font", "padding", "leftPadding", "rightPadding", "topPadding", "bottomPadding"]:
            self.assertEqual(tooltip.property(property_name), basic.property(property_name), property_name)
        self.assertEqual(self.js("String(background.color)", tooltip), self.js("String(background.color)", basic))
        self.assertEqual(self.js("String(background.border.color)", tooltip), self.js("String(background.border.color)", basic))
        basic.deleteLater(); basic_component.deleteLater()

    def test_native_codex_plugin_and_malformed_input_keep_builtin_boundary(self):
        plugin = self.package("private-plugin", "Owned Plugin", "CODEX_PLUGIN", "d" * 64)
        plugin["version"] = {"declared": None, "status": "MISSING", "loaded": None}
        self.window.setProperty("packagesJson", json.dumps([plugin])); self.open()
        self.module.setProperty("searchText", "CODEX_PLUGIN"); self.app.processEvents()
        self.assertEqual(self.js("filteredRows().length"), 1)
        self.assertIn("version saknas", self.children("settingsExtensionTitle")[0].property("text"))
        self.assertIn("CODEX_PLUGIN", self.children("settingsExtensionDetail")[0].property("text"))
        self.click(self.children("settingsPackagePreflightButton")[0])
        self.assertEqual(self.toggles.count(), 0)
        self.window.setProperty("packagesJson", "{malformed"); self.window.setProperty("packageResultJson", "{malformed")
        self.app.processEvents()
        self.assertEqual(self.js("packageRows().length"), 0)
        self.assertEqual(self.js("rows().length"), 1)
        self.assertEqual(self.module.property("searchText"), "CODEX_PLUGIN")
        self.assertFalse(self.warnings, self.warnings)

    def test_concrete_missing_changed_unknown_tooltips_hide_private_identity_and_hash(self):
        self.open(); self.click(self.children("settingsPackagePreflightButton")[0])
        for state, text in [("MISSING", "saknas"), ("CHANGED", "\u00e4ndrad"), ("UNKNOWN", "ok\u00e4nd")]:
            self.window.setProperty("packageResultJson", json.dumps(self.result(self.packages[0], "owned.txt", state)))
            self.app.processEvents()
            row = self.children("settingsPackageRow")[0]
            popup = row.findChild(QObject, "settingsPackageTooltip")
            self.assertIsNotNone(popup)
            tooltip = popup.property("text")
            self.assertIn("owned.txt: " + text, tooltip)
            self.assertNotIn(self.packages[0]["id"], tooltip); self.assertNotIn("f" * 64, tooltip)
            self.assertNotIn("authority", tooltip.lower())

    def test_builtin_row_style_matches_original_component(self):
        self.open()
        original = self.components / "BeforeSettingsExtensionsModule.qml"
        if not original.is_file(): original = self.components / "SettingsExtensionsModule.qml"
        before_component = QQmlComponent(self.engine, QUrl.fromLocalFile(str(original)))
        self.assertTrue(before_component.isReady(), [e.toString() for e in before_component.errors()])
        before = before_component.createWithInitialProperties({"width": 800, "height": 520,
                                                              "extensionsJson": json.dumps([self.builtin])})
        self.assertIsNotNone(before); before.setParentItem(self.window.contentItem()); before.setX(1200)
        QTest.qWait(20)
        old_rows = [item for item in self.visual_items(before)
                    if item.metaObject().indexOfProperty("modelData") >= 0
                    and item.metaObject().indexOfProperty("border") >= 0 and item.height() == 58]
        row = self.children("settingsContributionRow")[0]
        self.assertEqual(len(old_rows), 1)
        for name in ["color", "radius", "height"]:
            self.assertEqual(row.property(name), old_rows[0].property(name), name)
        self.assertEqual(self.js("border.color", row), self.js("border.color", old_rows[0]))
        old_titles = [item for item in self.visual_items(before) if item.property("text") == "Web  \u00b7  1.0.0"]
        new_title = next(item for item in self.children("settingsExtensionTitle") if item.property("text") == "Web  \u00b7  1.0.0")
        self.assertEqual(new_title.property("font"), old_titles[0].property("font"))
        before.deleteLater(); before_component.deleteLater()


if __name__ == "__main__":
    unittest.main()
