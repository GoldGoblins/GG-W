"""Installed SETTINGS narrow geometry and owned offscreen interaction checks.

Run with the installed repository interpreter:
  .venv-windows/Scripts/python.exe -X utf8 -B -m unittest -v tests.test_settings_narrow
No candidate builder, transform or private application state is used here.
"""
from __future__ import annotations

from contextlib import ExitStack
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class SettingsNarrowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from backend.test_artifact_budget import ArtifactBudget
        cls.contexts = ExitStack()
        cls.addClassCleanup(cls.contexts.close)
        outer = cls.contexts.enter_context(tempfile.TemporaryDirectory(prefix='gg-settings-narrow-'))
        cls.budget = cls.contexts.enter_context(ArtifactBudget(Path(outer)))
        cls.scratch = cls.budget.path
        cls.contexts.enter_context(patch.dict(os.environ, {
            'QT_QPA_PLATFORM': 'offscreen', 'QT_QUICK_BACKEND': 'software',
            'QT_QUICK_CONTROLS_STYLE': 'Basic', 'QML_DISABLE_DISK_CACHE': '1',
            'TEMP': str(cls.scratch), 'TMP': str(cls.scratch),
            'GG_RUNTIME_DIR': str(cls.scratch/'runtime'),
            'GG_DATA_HOME': str(cls.scratch/'data'),
            'XDG_CACHE_HOME': str(cls.scratch/'cache')}))
        from PySide6.QtGui import QFont, QFontDatabase, QGuiApplication
        from PySide6.QtQuick import QQuickItem, QQuickWindow
        cls.app = QGuiApplication.instance() or QGuiApplication([])
        if os.name == 'nt':
            fonts = Path(os.environ.get('SystemRoot', 'C:/Windows'))/'Fonts'
            for name in ('consola.ttf', 'consolab.ttf', 'segoeui.ttf', 'seguisym.ttf'):
                QFontDatabase.addApplicationFont(str(fonts/name))
            QFont.insertSubstitution('monospace', 'Consolas')

    def setUp(self):
        from PySide6.QtQml import QQmlEngine
        self.engine = QQmlEngine()
        self.objects, self.components, self.warnings = [], [], []
        self.engine.warnings.connect(lambda rows: self.warnings.extend(row.toString() for row in rows))

    def tearDown(self):
        from PySide6.QtCore import QCoreApplication, QEvent
        for obj in reversed(self.objects):
            if hasattr(obj, 'close'): obj.close()
            obj.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        self.engine.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        self.app.processEvents()
        self.budget.check_budget()
        self.assertFalse(self.warnings, self.warnings)

    def process(self):
        # Layout/polish passes are event driven; no native desktop input occurs.
        from PySide6.QtTest import QTest
        QTest.qWait(25)
        for _ in range(3): self.app.processEvents()

    def qml(self, source):
        from PySide6.QtCore import QUrl
        from PySide6.QtQml import QQmlComponent
        component = QQmlComponent(self.engine)
        component.setData(source.encode(), QUrl.fromLocalFile(str(ROOT/'qml/NarrowFixture.qml')))
        self.components.append(component)
        self.assertTrue(component.isReady(), [error.toString() for error in component.errors()])
        obj = component.create()
        self.assertIsNotNone(obj, [error.toString() for error in component.errors()])
        self.objects.append(obj)
        self.process()
        return obj

    def items(self, root):
        from PySide6.QtQuick import QQuickItem
        pending = [root] if isinstance(root, QQuickItem) else [root.contentItem()]
        result, seen = [], set()
        while pending:
            item = pending.pop()
            if id(item) in seen: continue
            seen.add(id(item)); result.append(item)
            self.assertLess(len(seen), 8192)
            pending.extend(item.childItems())
        return result

    def child(self, root, name):
        item = next((item for item in self.items(root) if item.objectName() == name), None)
        self.assertIsNotNone(item, name)
        return item

    def eval(self, obj, expression):
        from PySide6.QtQml import QQmlExpression, qmlContext
        expr = QQmlExpression(qmlContext(obj), obj, expression)
        value = expr.evaluate()
        self.assertFalse(expr.hasError(), expr.error().toString())
        return value[0] if isinstance(value, tuple) else value

    def keys(self, item, key):
        from PySide6.QtCore import QCoreApplication, QEvent, Qt
        from PySide6.QtGui import QKeyEvent
        item.forceActiveFocus(Qt.TabFocusReason)
        QCoreApplication.sendEvent(item, QKeyEvent(QEvent.KeyPress, key, Qt.NoModifier))
        QCoreApplication.sendEvent(item, QKeyEvent(QEvent.KeyRelease, key, Qt.NoModifier))
        self.process()

    def popup(self, width=340, height=440):
        # A visible Qt Window on the offscreen platform is an owned logical
        # scene, never a native displayed/activated desktop application.
        return self.qml('''import QtQuick
import QtQuick.Window
import "components" as GG
Window { width:1100; height:760; visible:true
 Item { width:''' + str(width+24) + ''';height:700
  GG.SettingsPopup { objectName:"candidate";visualWidth:''' + str(width) + ''';visualHeight:''' + str(height) + ''';visible:true;reducedMotion:true
   visualThemesJson:'[{"id":"obsidian-ledger","name":"Obsidian / Ledger"}]'
   visualProfilesJson:'[{"id":"standard","name":"Standard"}]'
   extensionsJson:'[{"id":"core","name":"A local contribution","version":"1","description":"Synthetic geometry fixture","enabled":true,"required":false}]'
   workspaceFoldersJson:'["/fixture/one","/fixture/two"]'
   visualSurfaceRegistryJson:'[{"id":"chat","title":"Chat","sourcePath":"qml/components/ChatPane.qml"},{"id":"workspace","title":"Workspace","sourcePath":"qml/components/Workspace.qml"}]'
  }
 }
}''')

    def module(self, name, width=340, properties=''):
        return self.qml('''import QtQuick
import QtQuick.Window
import "components" as GG
Window {width:1100;height:760;visible:true
 GG.''' + name + ''' {objectName:"module";width:''' + str(width) + ''';height:implicitHeight;''' + properties + '''}
}''')

    def assert_text_and_controls_within(self, root, *, text=True):
        from PySide6.QtCore import QPointF
        checked = 0
        for item in self.items(root):
            if not item.isVisible() or item.width() <= 0 or item.height() <= 0: continue
            color_key = item.property('colorKey')
            is_text = isinstance(color_key, str)
            is_control = ('GgButton' in item.metaObject().className()
                          or 'GgField' in item.metaObject().className()
                          or 'GgSlider' in item.metaObject().className()
                          or 'GgSwitch' in item.metaObject().className()
                          or 'GgCheck' in item.metaObject().className())
            if not (is_control or (text and is_text)): continue
            p = item.mapToItem(root, QPointF(0, 0))
            detail = (root.objectName(), item.objectName(), item.property('text'),
                      round(p.x(), 2), round(item.width(), 2), round(root.width(), 2))
            self.assertGreaterEqual(p.x(), -0.5, detail)
            self.assertLessEqual(p.x()+item.width(), root.width()+0.5, detail)
            self.assertGreater(item.height(), 0, detail)
            if is_text:
                self.assertLessEqual(float(item.property('paintedWidth') or 0), item.width()+1, detail)
            checked += 1
        self.assertGreater(checked, 2)

    def test_all_ten_actual_popup_pages_fit_340_and_keep_760_layout(self):
        for width in (340, 760):
            window = self.popup(width)
            popup = self.child(window, 'candidate')
            self.assertEqual(popup.width(), width)
            self.assertEqual(popup.property('sidebarCompact'), width == 340)
            for page in ('PROFILES', 'SURFACES', 'EDITOR', 'APPEARANCE', 'LAYOUT',
                         'CHAT', 'WORKSPACE', 'ACTIVITY', 'DEVELOPER', 'EXTENSIONS'):
                with self.subTest(width=width, page=page):
                    popup.setProperty('page', page)
                    self.process()
                    if page == 'PROFILES': module = self.child(window, 'settingsProfilesModule')
                    elif page == 'SURFACES': module = self.child(window, 'settingsSurfacesModule')
                    elif page == 'EDITOR': module = self.child(window, 'settingsVisualEditorModule')
                    else:
                        name = 'Settings' + page.title() + 'Module'
                        module = next(item for item in self.items(window)
                                      if name in item.metaObject().className())
                    self.assertGreater(module.width(), 0)
                    self.assertGreater(module.height(), 0)
                    if width == 340: self.assert_text_and_controls_within(module)
            self.assertEqual(popup.property('page'), 'EXTENSIONS')

    def test_profiles_long_ids_save_reset_keys_and_focus_scroll(self):
        from PySide6.QtCore import QPointF, Qt
        window = self.popup()
        popup = self.child(window, 'candidate')
        popup.setProperty('page', 'PROFILES')
        popup.setProperty('visualThemesJson', json.dumps([{'id':'obsidian-ledger','name':'LongThemeNameWithoutBreaks'*4}]))
        popup.setProperty('visualProfilesJson', json.dumps([{'id':'standard','name':'LongProfileNameWithoutBreaks'*4}]))
        popup.setProperty('visualProfileId', 'LongProfileIdentityWithoutBreaks'*4)
        popup.setProperty('visualThemeId', 'LongThemeIdentityWithoutBreaks'*4)
        self.process()
        module = self.child(window, 'settingsProfilesModule')
        self.assert_text_and_controls_within(module)
        theme_field = self.child(window, 'settingsThemeName')
        profile_field = self.child(window, 'settingsProfileName')
        self.assertEqual(theme_field.width(), module.width())
        self.assertEqual(profile_field.width(), module.width())
        received = []
        popup.visualSaveThemeRequested.connect(lambda value: received.append(('theme', value)))
        popup.visualSaveProfileRequested.connect(lambda value: received.append(('profile', value)))
        popup.visualResetProfileRequested.connect(lambda: received.append(('reset', None)))
        theme_field.setProperty('text', '  test-theme  ')
        profile_field.setProperty('text', '  test-profile  ')
        for name in ('settingsSaveTheme', 'settingsSaveProfile', 'settingsResetProfile'):
            self.keys(self.child(window, name), Qt.Key_Return)
        self.assertEqual(received, [('theme','test-theme'),('profile','test-profile'),('reset',None)])
        reset = self.child(window, 'settingsResetProfile')
        flick = self.child(module, 'settingsNarrowScroll')
        self.assertGreater(flick.property('contentY'), 0)
        p = reset.mapToItem(flick, QPointF(0,0))
        self.assertGreaterEqual(p.y(), -0.5)
        self.assertLessEqual(p.y()+reset.height(), flick.height()+0.5)

    def test_actual_frame_controls_and_wrapped_toggle_copy_remain_inside(self):
        window = self.popup()
        popup = self.child(window, 'candidate')
        popup.setProperty('page', 'APPEARANCE'); self.process()
        border = self.child(window, 'settingsBorderSlider')
        radius = self.child(window, 'settingsRadiusSlider')
        self.assertGreater(border.width(), 0)
        self.assertEqual(border.width(), radius.width())
        self.assertGreater(radius.y(), border.y())
        for page in ('CHAT', 'DEVELOPER', 'WORKSPACE', 'LAYOUT', 'ACTIVITY'):
            popup.setProperty('page', page); self.process()
            name = 'Settings'+page.title()+'Module'
            module = next(item for item in self.items(window) if name in item.metaObject().className())
            self.assert_text_and_controls_within(module)
            body_items = [item for item in module.childItems() if item.metaObject().className() == 'QQuickColumn']
            if body_items:
                body = body_items[0]
                self.assertLessEqual(body.y()+float(body.property('implicitHeight')), module.height()+0.5)

    def test_extensions_filter_actions_and_row_copy_have_narrow_space(self):
        from PySide6.QtCore import Qt
        window = self.popup()
        popup = self.child(window, 'candidate')
        popup.setProperty('page', 'EXTENSIONS'); self.process()
        module = self.child(window, 'settingsExtensionsModule')
        self.assert_text_and_controls_within(module)
        search = self.child(window, 'settingsExtensionSearch')
        refresh = self.child(window, 'settingsPackagesRefreshButton')
        self.assertGreater(refresh.y(), search.y())
        reset = next(item for item in self.items(module) if item.property('text') == 'RESET STANDARD')
        actions = []
        popup.resetExtensionsRequested.connect(lambda: actions.append('reset'))
        popup.packagesRefreshRequested.connect(lambda: actions.append('refresh'))
        self.keys(reset, Qt.Key_Space)
        self.keys(refresh, Qt.Key_Return)
        self.assertEqual(actions, ['reset','refresh'])
        self.assertEqual(len([item for item in self.items(module) if item.objectName() == 'settingsContributionRow']), 1)

    def test_narrow_search_results_keep_title_and_destination_separate(self):
        window = self.popup()
        popup = self.child(window, 'candidate')
        popup.setProperty('searchText', ' ')
        popup.setProperty('searchText', 'editor'); self.process()
        module = self.child(window, 'settingsSearchModule')
        self.assert_text_and_controls_within(module)
        titles = [item for item in self.items(module)
                  if item.property('colorKey') == 'ui.SettingsSearchModule.2']
        self.assertGreater(len(titles), 0)
        for title in titles:
            destination = next(item for item in title.parentItem().childItems()
                               if item.property('colorKey') == 'ui.SettingsSearchModule.3')
            self.assertGreaterEqual(destination.y(), title.y()+title.height())

    def test_surfaces_and_editor_keep_long_names_actions_and_source_usable(self):
        window = self.popup()
        popup = self.child(window, 'candidate')
        popup.setProperty('visualSurfaceRegistryJson', json.dumps([
            {'id':'long-surface-id'*8+str(index), 'title':'LongSurfaceTitleWithoutBreaks'*4,
             'sourcePath':'qml/components/LongSourceFile.qml'} for index in range(8)]))
        popup.setProperty('visualSelectedSurface', 'long-surface-id'*8)
        popup.setProperty('visualSourcePath', '/fixture/'+'long-path/'*20+'source.qml')
        popup.setProperty('visualSourceStatus', 'A long source buffer status without effects '*8)
        for page, module_name in (('SURFACES','settingsSurfacesModule'), ('EDITOR','settingsVisualEditorModule')):
            popup.setProperty('page', page); self.process()
            module = self.child(window, module_name)
            self.assert_text_and_controls_within(module)
            flick = self.child(module, 'settingsNarrowScroll')
            self.assertTrue(flick.property('interactive'))
            self.assertTrue(flick.property('clip'))
            self.assertGreater(flick.property('contentHeight'), flick.height())

    def test_wide_geometry_keeps_existing_controls_and_fixed_module_heights(self):
        window = self.popup(760)
        popup = self.child(window, 'candidate')
        popup.setProperty('page','PROFILES'); self.process()
        module = self.child(window, 'settingsProfilesModule')
        self.assertFalse(module.property('narrow'))
        theme = self.child(window, 'settingsThemeSaveRow')
        profile = self.child(window, 'settingsProfileSaveRow')
        self.assertEqual(theme.property('columns'),2)
        self.assertEqual(profile.property('columns'),3)
        theme_field = self.child(window, 'settingsThemeName')
        profile_field = self.child(window, 'settingsProfileName')
        save_theme = self.child(window, 'settingsSaveTheme')
        save_profile = self.child(window, 'settingsSaveProfile')
        reset_profile = self.child(window, 'settingsResetProfile')
        self.assertEqual(theme_field.width(), min(240, module.width()-save_theme.property('implicitWidth')-8))
        self.assertEqual(profile_field.width(), min(260, module.width()-save_profile.property('implicitWidth')-8))
        self.assertEqual(save_theme.y(),0)
        self.assertEqual(save_profile.y(),0)
        self.assertEqual(reset_profile.y(),0)
        self.assertFalse(self.child(module,'settingsNarrowScroll').property('interactive'))
        for page, expected in (('LAYOUT',328),('WORKSPACE',430),('DEVELOPER',196),('ACTIVITY',106),('EXTENSIONS',520)):
            popup.setProperty('page',page); self.process()
            name='Settings'+page.title()+'Module'
            item=next(item for item in self.items(window) if name in item.metaObject().className())
            self.assertFalse(item.property('narrow'))
            if page == 'ACTIVITY' and item.metaObject().indexOfProperty('permissionStatusJson') >= 0:
                # The separate status feature intentionally adds real text and
                # a refresh action; preserve the other modules' fixed geometry.
                copy = self.child(item, 'settingsPermissionCopy')
                refresh = self.child(item, 'settingsPermissionRefresh')
                self.assertGreaterEqual(item.height(), expected)
                self.assertLessEqual(copy.property('implicitHeight'), copy.height() + 1)
                self.assertLessEqual(copy.y() + copy.height(), refresh.y())
                self.assertGreaterEqual(refresh.x(), 0)
                self.assertLessEqual(refresh.x() + refresh.width(), item.width())
                self.assertLessEqual(refresh.y() + refresh.height(), item.height())
            else:
                self.assertEqual(item.height(),expected)

    def test_narrow_scroll_does_not_displace_wide_layout_after_resize(self):
        from PySide6.QtCore import Qt
        window = self.popup()
        popup = self.child(window,'candidate')
        popup.setProperty('page','PROFILES')
        popup.setProperty('visualProfilesJson',json.dumps([
            {'id':str(index),'name':'Long profile name '*5} for index in range(12)]))
        self.process()
        module=self.child(window,'settingsProfilesModule')
        reset=self.child(window,'settingsResetProfile')
        self.keys(reset,Qt.Key_Return)
        flick=self.child(module,'settingsNarrowScroll')
        self.assertGreater(flick.property('contentY'),0)
        popup.parentItem().setWidth(1100)
        popup.setProperty('visualWidth',760)
        self.process()
        self.assertFalse(module.property('narrow'))
        self.assertFalse(flick.property('interactive'))
        self.assertEqual(flick.property('contentY'),0)
        self.assertFalse(flick.property('clip'))

    def test_existing_workspace_all_settings_footer_stacks_and_close_is_reachable(self):
        from PySide6.QtCore import QPointF, Qt
        for width in (340,760):
            window=self.module('SettingsSurface',width)
            surface=self.child(window,'module')
            surface.setHeight(440)
            self.process()
            footer=self.child(window,'settingsAllFooter')
            close=next(item for item in self.items(footer) if item.property('text')=='Close settings')
            reset=next(item for item in self.items(footer) if item.property('text')=='Reset standard layout')
            received=[]
            surface.closeRequested.connect(lambda:received.append('close'))
            self.keys(close,Qt.Key_Return)
            self.assertEqual(received,['close'])
            if width==340:
                self.assert_text_and_controls_within(surface)
                self.assertGreater(close.mapToItem(footer,QPointF()).y(),reset.mapToItem(footer,QPointF()).y())
                flick=self.child(window,'settingsModulesScroll')
                p=close.mapToItem(flick,QPointF())
                self.assertGreaterEqual(p.y(),-0.5)
                self.assertLessEqual(p.y()+close.height(),flick.height()+0.5)
            else:
                self.assertEqual(footer.height(),44)
                self.assertEqual(close.y(),reset.y())


if __name__ == '__main__':
    unittest.main(verbosity=2)
