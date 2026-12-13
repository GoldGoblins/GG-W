"""Installed SETTINGS toggle/selector keyboard, AT and owner-state contracts.

Run: .venv-windows/Scripts/python.exe -X utf8 -B -m unittest -v tests.test_settings_controls
All input goes to owned offscreen Qt objects; no global/native input is used.
"""
from __future__ import annotations

from contextlib import ExitStack
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))


class SettingsControlsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from backend.test_artifact_budget import ArtifactBudget
        cls.contexts=ExitStack()
        cls.addClassCleanup(cls.contexts.close)
        outer=cls.contexts.enter_context(tempfile.TemporaryDirectory(prefix='gg-settings-controls-'))
        cls.budget=cls.contexts.enter_context(ArtifactBudget(Path(outer)))
        cls.scratch=cls.budget.path
        cls.contexts.enter_context(patch.dict(os.environ,{
            'QT_QPA_PLATFORM':'offscreen','QT_QUICK_BACKEND':'software',
            'QT_QUICK_CONTROLS_STYLE':'Basic','QML_DISABLE_DISK_CACHE':'1',
            'TEMP':str(cls.scratch),'TMP':str(cls.scratch),
            'GG_RUNTIME_DIR':str(cls.scratch/'runtime'),'GG_DATA_HOME':str(cls.scratch/'data'),
            'XDG_CACHE_HOME':str(cls.scratch/'cache')}))
        from PySide6.QtGui import QGuiApplication,QFontDatabase,QFont
        from PySide6.QtQuick import QQuickItem,QQuickWindow
        cls.app=QGuiApplication.instance() or QGuiApplication([])
        if os.name=='nt':
            fonts=Path(os.environ.get('SystemRoot','C:/Windows'))/'Fonts'
            for name in ('consola.ttf','consolab.ttf','segoeui.ttf','seguisym.ttf'):
                QFontDatabase.addApplicationFont(str(fonts/name))
            QFont.insertSubstitution('monospace','Consolas')

    def setUp(self):
        from PySide6.QtQml import QQmlEngine
        self.engine=QQmlEngine()
        self.objects,self.components,self.warnings=[],[],[]
        self.engine.warnings.connect(lambda rows:self.warnings.extend(row.toString() for row in rows))

    def tearDown(self):
        from PySide6.QtCore import QCoreApplication,QEvent
        for obj in reversed(self.objects):
            if hasattr(obj,'close'):obj.close()
            obj.deleteLater()
        QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
        self.engine.deleteLater()
        QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
        self.app.processEvents()
        self.budget.check_budget()
        self.assertFalse(self.warnings,self.warnings)

    def process(self):
        from PySide6.QtTest import QTest
        QTest.qWait(25)
        for _ in range(3):self.app.processEvents()

    def qml(self,source):
        from PySide6.QtCore import QUrl
        from PySide6.QtQml import QQmlComponent
        component=QQmlComponent(self.engine)
        component.setData(source.encode(),QUrl.fromLocalFile(str(ROOT/'qml/ControlsFixture.qml')))
        self.components.append(component)
        self.assertTrue(component.isReady(),[error.toString() for error in component.errors()])
        obj=component.create()
        self.assertIsNotNone(obj,[error.toString() for error in component.errors()])
        self.objects.append(obj);self.process()
        return obj

    def items(self,root):
        from PySide6.QtQuick import QQuickItem
        pending=[root] if isinstance(root,QQuickItem) else [root.contentItem()]
        seen,result=set(),[]
        while pending:
            item=pending.pop()
            if id(item) in seen:continue
            seen.add(id(item));result.append(item);pending.extend(item.childItems())
            self.assertLess(len(seen),8192)
        return result

    def child(self,root,name):
        item=next((item for item in self.items(root) if item.objectName()==name),None)
        self.assertIsNotNone(item,name)
        return item

    def eval(self,item,expression):
        from PySide6.QtQml import QQmlExpression,qmlContext
        expr=QQmlExpression(qmlContext(item),item,expression)
        result=expr.evaluate()
        self.assertFalse(expr.hasError(),expr.error().toString())
        return result[0] if isinstance(result,tuple) else result

    def keys(self,item,key,*,repeat=False):
        from PySide6.QtCore import QCoreApplication,QEvent,Qt
        from PySide6.QtGui import QKeyEvent
        item.forceActiveFocus(Qt.TabFocusReason)
        QCoreApplication.sendEvent(item,QKeyEvent(QEvent.KeyPress,key,Qt.NoModifier,'',repeat,1))
        QCoreApplication.sendEvent(item,QKeyEvent(QEvent.KeyRelease,key,Qt.NoModifier))
        self.process()

    def mouse(self,window,item):
        # QTest sends events to this offscreen QWindow, never the system cursor.
        from PySide6.QtCore import QPointF,Qt
        from PySide6.QtTest import QTest
        point=item.mapToScene(QPointF(item.width()/2,item.height()/2)).toPoint()
        QTest.mouseClick(window,Qt.LeftButton,Qt.NoModifier,point)
        self.process()

    def at(self,item,action='toggle',*,advertised=True):
        from PySide6.QtGui import QAccessible,QAccessibleActionInterface
        interface=QAccessible.queryAccessibleInterface(item)
        self.assertIsNotNone(interface,item.objectName())
        actions=interface.actionInterface()
        self.assertIsNotNone(actions,item.objectName())
        name=QAccessibleActionInterface.toggleAction() if action=='toggle' else QAccessibleActionInterface.pressAction()
        if advertised:self.assertIn(name,actions.actionNames())
        actions.doAction(name);self.process()

    def generic(self,kind):
        return self.qml('''import QtQuick
import QtQuick.Window
import "components" as GG
Window {id:owner;width:500;height:160;visible:true
 property bool state:false;property bool accept:false;property bool requested:false;property int calls:0
 property color expectedEdge:GG.GGTheme.edge;property color expectedBright:GG.GGTheme.bright
 GG.'''+kind+''' {objectName:"control";x:12;y:12;width:320;checked:owner.state;text:"Existing bound choice"
  onToggled:function(checked){owner.requested=checked;owner.calls+=1;if(owner.accept)owner.state=checked}
 }
}''')

    def test_check_and_switch_keyboard_AT_mouse_keep_owner_binding(self):
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QAccessible
        for kind in ('GgCheck','GgSwitch'):
            with self.subTest(kind=kind):
                window=self.generic(kind);control=self.child(window,'control')
                self.assertEqual(self.eval(control,'Accessible.role'),QAccessible.Role.CheckBox.value)
                self.assertTrue(self.eval(control,'Accessible.checkable'))
                self.assertEqual(self.eval(control,'Accessible.name'),'Existing bound choice')
                for key in (Qt.Key_Return,Qt.Key_Enter,Qt.Key_Space):self.keys(control,key)
                self.at(control)
                self.at(control,'press',advertised=False)
                self.mouse(window,control)
                self.assertEqual(window.property('calls'),6)
                self.assertTrue(window.property('requested'))
                self.assertFalse(control.property('checked'))
                # The owner's refusal kept the control unchecked; external
                # updates still reach it after every actual action path.
                window.setProperty('state',True);self.process()
                self.assertTrue(control.property('checked'))
                self.assertTrue(self.eval(control,'Accessible.checked'))
                window.setProperty('accept',True)
                self.keys(control,Qt.Key_Return)
                self.assertFalse(window.property('state'))
                self.assertFalse(control.property('checked'))
                self.at(control)
                self.assertTrue(window.property('state'))
                self.mouse(window,control)
                self.assertFalse(window.property('state'))
                self.assertEqual(window.property('calls'),9)

    def test_check_and_switch_disabled_hidden_and_repeat_have_no_effect(self):
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QAccessible
        for kind in ('GgCheck','GgSwitch'):
            window=self.generic(kind);control=self.child(window,'control')
            for key in (Qt.Key_Return,Qt.Key_Enter,Qt.Key_Space):self.keys(control,key,repeat=True)
            self.assertEqual(window.property('calls'),0)
            control.setProperty('enabled',False)
            self.assertTrue(QAccessible.queryAccessibleInterface(control).state().disabled)
            self.keys(control,Qt.Key_Space);self.at(control)
            self.at(control,'press',advertised=False)
            self.mouse(window,control)
            self.assertEqual(window.property('calls'),0)
            control.setProperty('enabled',True);control.setProperty('visible',False)
            self.keys(control,Qt.Key_Return);self.at(control)
            self.at(control,'press',advertised=False)
            self.assertEqual(window.property('calls'),0)
            control.setProperty('visible',True)
            self.keys(control,Qt.Key_Return)
            self.assertEqual(window.property('calls'),1)

    def test_tab_moves_between_actual_checkbox_and_switch(self):
        from PySide6.QtCore import QCoreApplication,QEvent,Qt
        from PySide6.QtGui import QKeyEvent
        window=self.qml('''import QtQuick
import QtQuick.Window
import "components" as GG
Window {width:500;height:120;visible:true
 GG.GgCheck {objectName:"first";text:"First";x:10;y:10}
 GG.GgSwitch {objectName:"second";text:"Second";x:150;y:10}
}''')
        first=self.child(window,'first');second=self.child(window,'second')
        first.forceActiveFocus(Qt.TabFocusReason);self.process()
        QCoreApplication.sendEvent(window,QKeyEvent(QEvent.KeyPress,Qt.Key_Tab,Qt.NoModifier))
        QCoreApplication.sendEvent(window,QKeyEvent(QEvent.KeyRelease,Qt.Key_Tab,Qt.NoModifier))
        self.process()
        self.assertTrue(second.hasActiveFocus())

    def test_all_six_actual_consumer_handlers_emit_requested_owner_value(self):
        from PySide6.QtCore import Qt
        cases=(('SettingsChatModule','showOpenTabInInput','showOpenTabInInputChangedByUser','GgCheck'),
               ('SettingsDeveloperModule','showDemoFixtures','demoVisibilityChangedByUser','GgSwitch'),
               ('SettingsDeveloperModule','showProductSourceTabs','productSourceTabsChangedByUser','GgSwitch'),
               ('SettingsLayoutModule','desktopShell','desktopShellChangedByUser','GgSwitch'),
               ('SettingsWorkspaceModule','showInnerEditorChrome','showInnerEditorChromeChangedByUser','GgCheck'),
               ('SettingsWorkspaceModule','workspaceTrusted','workspaceTrustedChangedByUser','GgCheck'))
        for kind,prop,signal,control_kind in cases:
            with self.subTest(module=kind,prop=prop):
                window=self.qml('''import QtQuick
import QtQuick.Window
import "components" as GG
Window {id:owner;width:700;height:700;visible:true;property bool state:false;property bool requested:false;property int calls:0;property bool accept:false
 GG.'''+kind+''' {objectName:"module";width:340;height:implicitHeight;'''+prop+''':owner.state
  on'''+signal[0].upper()+signal[1:]+''':function(value){owner.requested=value;owner.calls++;if(owner.accept)owner.state=value}
 }
}''')
                module=self.child(window,'module')
                control=next(item for item in self.items(module)
                             if control_kind in item.metaObject().className()
                             and self.eval(item,'checked')==False
                             and self._control_matches(item,prop))
                self.keys(control,Qt.Key_Return)
                self.assertEqual(window.property('calls'),1)
                self.assertTrue(window.property('requested'))
                self.assertFalse(control.property('checked'))
                window.setProperty('state',True);self.process()
                self.assertTrue(control.property('checked'))
                window.setProperty('accept',True)
                self.at(control)
                self.assertEqual(window.property('calls'),2)
                self.assertFalse(window.property('requested'))
                self.assertFalse(window.property('state'))
                self.assertFalse(control.property('checked'))

    def _control_matches(self,item,prop):
        labels={'showOpenTabInInput':'Show the open tab name in the input frame',
                'showDemoFixtures':'Show DEMO / SAMPLE fixtures','showProductSourceTabs':'Show product source files',
                'desktopShell':'Interactive desktop','showInnerEditorChrome':'Show inner CODE frame',
                'workspaceTrusted':'Trust workspace'}
        return item.property('text')==labels[prop]

    def test_workspace_host_radio_keys_AT_and_disabled_hidden_repeat_guards(self):
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QAccessible
        window=self.qml('''import QtQuick
import QtQuick.Window
import "components" as GG
Window {id:owner;width:700;height:700;visible:true;property int calls:0;property string selected:"CODE"
 GG.SettingsWorkspaceModule {objectName:"module";width:340;height:implicitHeight;hostKind:owner.selected
  onHostKindChangedByUser:function(value){owner.calls++;owner.selected=value}
 }
}''')
        module=self.child(window,'module');web=self.child(window,'settingsHostChoiceWEB')
        self.assertEqual(self.eval(web,'Accessible.role'),QAccessible.Role.RadioButton.value)
        self.assertEqual(self.eval(web,'Accessible.name'),'WEB')
        self.keys(web,Qt.Key_Return)
        self.assertEqual(window.property('selected'),'WEB')
        self.assertTrue(self.eval(web,'Accessible.checked'))
        game=self.child(window,'settingsHostChoiceGAME_ENGINE')
        self.assertEqual(self.eval(game,'Accessible.name'),'GAME ENGINE')
        self.at(game)
        self.assertEqual(window.property('selected'),'GAME_ENGINE')
        self.keys(web,Qt.Key_Space,repeat=True)
        self.assertEqual(window.property('calls'),2)
        module.setProperty('extensionsJson','[{"hostKind":"WEB","enabled":false}]');self.process()
        self.assertFalse(web.isEnabled())
        self.assertTrue(QAccessible.queryAccessibleInterface(web).state().disabled)
        self.keys(web,Qt.Key_Enter);self.at(web)
        self.at(web,'press',advertised=False)
        self.assertEqual(window.property('calls'),2)
        module.setProperty('extensionsJson','[]');web.setProperty('visible',False)
        self.keys(web,Qt.Key_Return);self.at(web)
        self.assertEqual(window.property('calls'),2)
        web.setProperty('visible',True);self.at(web,'press',advertised=False)
        self.assertEqual(window.property('calls'),3)
        self.assertEqual(window.property('selected'),'WEB')

    def test_swatch_radio_keyboard_AT_and_guarded_repeat_reuse_choice(self):
        from PySide6.QtCore import Qt
        window=self.qml('''import QtQuick
import QtQuick.Window
import "components" as GG
Window {id:owner;width:700;height:700;visible:true;property int calls:0;property string selected:""
 GG.SettingsAppearanceModule {objectName:"module";width:340;height:implicitHeight
  onPaletteRolesChangedByUser:function(value){owner.calls++;owner.selected=value[selectedRole]||"";paletteRoles=value}
 }
}''')
        module=self.child(window,'module')
        cells=[item for item in self.items(module) if item.objectName()=='appearanceRoleSwatch']
        self.assertEqual(len(cells),64)
        cell=cells[0];value=cell.property('modelData')
        self.at(cell)
        self.assertEqual(window.property('selected'),value)
        self.assertTrue(self.eval(cell,'Accessible.checked'))
        self.keys(cell,Qt.Key_Return)
        self.at(cell,'press',advertised=False)
        self.assertEqual(window.property('calls'),3)
        for key in (Qt.Key_Return,Qt.Key_Enter,Qt.Key_Space):self.keys(cell,key,repeat=True)
        self.assertEqual(window.property('calls'),3)
        cell.setProperty('enabled',False);self.keys(cell,Qt.Key_Space);self.at(cell)
        self.assertEqual(window.property('calls'),3)
        cell.setProperty('enabled',True);cell.setProperty('visible',False)
        self.keys(cell,Qt.Key_Enter);self.at(cell)
        self.assertEqual(window.property('calls'),3)
        cell.setProperty('visible',True)
        self.keys(cell,Qt.Key_Right)
        self.assertFalse(cell.hasActiveFocus())
        self.assertEqual(sum(item.hasActiveFocus() for item in cells),1)

    def test_existing_native_combo_and_slider_keep_real_keyboard_behavior(self):
        from PySide6.QtCore import Qt
        window=self.qml('''import QtQuick
import QtQuick.Window
import "components" as GG
Window {id:owner;width:700;height:700;visible:true;property int moves:0
 GG.SettingsAppearanceModule {objectName:"appearance";width:340;height:implicitHeight}
 GG.SettingsLayoutModule {objectName:"layout";y:450;width:340;height:implicitHeight
  onChatWidthRatioChangedByUser:function(value){owner.moves++;chatWidthRatio=value}
 }
}''')
        combo=self.child(window,'appearanceRoleSelector')
        index=combo.property('currentIndex')
        self.keys(combo,Qt.Key_Down)
        self.assertEqual(combo.property('currentIndex'),index+1)
        layout=self.child(window,'layout')
        slider=next(item for item in self.items(layout)
                    if item.property('uiColorScope')=='ui.widget.SettingsLayoutModule.GgSlider.2')
        value=slider.property('value')
        self.keys(slider,Qt.Key_Right)
        self.assertGreater(slider.property('value'),value)
        self.assertEqual(window.property('moves'),1)

    def test_unfocused_control_geometry_and_focus_edges_use_existing_tokens(self):
        from PySide6.QtCore import Qt
        for kind in ('GgCheck','GgSwitch'):
            window=self.generic(kind);control=self.child(window,'control')
            window.contentItem().forceActiveFocus(Qt.OtherFocusReason);self.process()
            label=next(item for item in control.childItems() if item.property('colorKey') is not None)
            track=next(item for item in control.childItems() if item.metaObject().className()=='QQuickRectangle')
            self.assertEqual(control.property('implicitHeight'),22)
            self.assertEqual(track.width(),12 if kind=='GgCheck' else 28)
            self.assertEqual(track.height(),12 if kind=='GgCheck' else 14)
            self.assertEqual(label.x(),track.width()+8)
            before=(control.width(),control.height(),label.x(),label.y(),track.x(),track.y())
            self.assertEqual(self.eval(track,'border.color'),window.property('expectedEdge'))
            self.keys(control,Qt.Key_Return)
            self.assertEqual(self.eval(track,'border.color'),window.property('expectedBright'))
            self.assertEqual(before,(control.width(),control.height(),label.x(),label.y(),track.x(),track.y()))

    def test_popup_raw_sidebar_and_reset_have_focus_borders_only_when_focused(self):
        from PySide6.QtCore import Qt
        window=self.qml('''import QtQuick
import QtQuick.Window
import "components" as GG
Window {width:1100;height:760;visible:true;property color expectedBright:GG.GGTheme.bright
 Item {width:1100;height:760
  GG.SettingsPopup {objectName:"popup";visualWidth:340;visualHeight:600;visible:true;reducedMotion:true}
  Item {objectName:"focusSink";x:900;y:650;width:1;height:1;activeFocusOnTab:true}
 }
}''')
        popup=self.child(window,'popup')
        focus_sink=self.child(window,'focusSink')
        controls=[(self.child(window,'settingsSidebarToggleControl'),self.child(window,'settingsSidebarToggleFocusBorder')),
                  (self.child(window,'settingsResetButton'),self.child(window,'settingsResetFocusBorder'))]
        for width in (340,760):
            popup.setProperty('visualWidth',width)
            focus_sink.forceActiveFocus(Qt.OtherFocusReason);self.process()
            self.assertEqual(popup.width(),width)
            inactive=window.grabWindow()
            self.assertFalse(inactive.isNull())
            for control,border in controls:
                with self.subTest(width=width,control=control.objectName()):
                    self.assertFalse(control.hasActiveFocus())
                    self.assertFalse(border.isVisible())
                    self.assertEqual(self.eval(border,'border.width'),0)
                    geometry=(control.x(),control.y(),control.width(),control.height())
                    control.forceActiveFocus(Qt.TabFocusReason);self.process()
                    self.assertTrue(control.hasActiveFocus())
                    self.assertTrue(border.isVisible())
                    self.assertEqual(self.eval(border,'border.width'),1)
                    self.assertEqual(self.eval(border,'border.color'),window.property('expectedBright'))
                    self.assertEqual(geometry,(control.x(),control.y(),control.width(),control.height()))
                    focused=window.grabWindow()
                    self.assertFalse(focused.isNull())
                    self.assertFalse(inactive==focused,'Focus edge must appear in the actual software render')
                    focus_sink.forceActiveFocus(Qt.OtherFocusReason);self.process()
                    self.assertFalse(border.isVisible())
                    self.assertEqual(self.eval(border,'border.width'),0)
                    self.assertTrue(inactive==window.grabWindow(),'Unfocused pixels must return exactly')


if __name__=='__main__':unittest.main(verbosity=2)
