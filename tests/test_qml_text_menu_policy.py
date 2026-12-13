"""Real Basic-derived editor menus; no desktop input, providers or user state."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from backend.qml_text_menu_policy import configure
from backend.test_artifact_budget import ArtifactBudget

ROOT = Path(__file__).resolve().parents[1]

PROBE = r'''
import json,os
from pathlib import Path
from PySide6.QtCore import QObject,QPoint,Qt,QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtTest import QTest
from backend.qml_text_menu_policy import configure
style=os.environ['GG_MENU_PROBE_STYLE']
if style=='GGControls':configure(os.environ,project_root=Path.cwd(),platform='win32')
app=QGuiApplication([]);engine=QQmlApplicationEngine();warnings=[]
engine.warnings.connect(lambda rows:warnings.extend(x.toString() for x in rows))
engine.loadData(b''' + "'''" + r'''
import QtQuick
import QtQuick.Controls
import "components" as GG
ApplicationWindow {
 id:window;width:700;height:430;visible:true
 TextArea{id:area;objectName:"area";x:10;y:10;width:280;height:100;text:"original area"}
 TextField{id:field;objectName:"field";x:10;y:160;width:280;height:40;text:"original field"}
 GG.GgField{id:gg;objectName:"gg";x:10;y:230;width:280;text:"original GG"}
 function editor(name){return name==="area"?area:name==="field"?field:gg}
 function inspect(name){var e=editor(name),m=e.ContextMenu.menu,actions=[],labels=[];
   for(var i=0;i<m.count;++i){var a=m.itemAt(i).action;if(a){actions.push(String(a.shortcut));labels.push(a.text)}}
   return JSON.stringify({popupType:m.popupType,count:m.count,shortcuts:actions,labels:labels,
     geometry:{implicitWidth:e.implicitWidth,implicitHeight:e.implicitHeight,padding:e.padding,
       left:e.leftPadding,right:e.rightPadding,top:e.topPadding,bottom:e.bottomPadding,
       family:e.font.family,size:e.font.pixelSize,color:String(e.color),selection:String(e.selectionColor)}})
 }
 function action(name,index){var e=editor(name);e.ContextMenu.menu.itemAt(index).action.trigger()}
 function menu(name){return editor(name).ContextMenu.menu}
 function readonly(name,v){editor(name).readOnly=v}
}
''' + "'''" + r''',QUrl.fromLocalFile(str(Path.cwd()/'qml/menu-policy-probe.qml')))
assert engine.rootObjects(),warnings
window=engine.rootObjects()[0];QTest.qWait(20)
geometry={};results=[]
for name,pos in [('area',QPoint(100,50)),('field',QPoint(100,180)),('gg',QPoint(100,240))]:
 editor=window.findChild(QObject,name);state=json.loads(window.inspect(name));geometry[name]=state['geometry']
 if style!='GGControls':continue
 assert state['popupType']==0 and state['count']==9 and state['shortcuts']==['']*7,state
 QTest.mouseClick(window,Qt.RightButton,pos=pos);QTest.qWait(30)
 assert len(app.topLevelWindows())==1,'Text menu created another native window'
 QTest.keyClick(window,Qt.Key_Escape);app.processEvents()
 editor.forceActiveFocus();app.processEvents()
 window.action(name,8);assert editor.property('selectedText')==editor.property('text')
 window.action(name,4);assert app.clipboard().text()==editor.property('text')
 window.action(name,3);assert editor.property('text')==''
 app.clipboard().setText('own menu paste');window.action(name,5);assert editor.property('text')=='own menu paste'
 window.action(name,0);assert editor.property('text')==''
 window.action(name,1);assert editor.property('text')=='own menu paste'
 window.action(name,8);window.action(name,6);assert editor.property('text')==''
 app.clipboard().setText('own editor shortcut');QTest.keyClick(window,Qt.Key_V,Qt.ControlModifier);app.processEvents()
 assert editor.property('text')=='own editor shortcut','Focused editor Ctrl+V stopped working'
 window.action(name,8);QTest.keyClick(window,Qt.Key_C,Qt.ControlModifier);app.processEvents()
 assert app.clipboard().text()=='own editor shortcut','Focused editor Ctrl+C stopped working'
 window.readonly(name,True);window.action(name,8);window.action(name,5)
 assert editor.property('text')=='own editor shortcut','Read-only editor changed'
 window.readonly(name,False)
 results.append({'editor':name,'actions':7,'shortcuts_empty':True,'popup_item':True,'one_window':True,'actions_and_keyboard':True,'read_only':True})
# Check all instantiated actions, including any inherited menu that might
# otherwise survive replacement with a hidden window-scoped shortcut.
active=[]
for obj in engine.findChildren(QObject)+window.findChildren(QObject):
 if obj.inherits('QQuickAction'):
  value=obj.property('shortcut')
  if value not in (None,''):active.append(str(value))
if style=='GGControls':assert not active,active
assert not warnings,warnings
print(json.dumps({'geometry':geometry,'results':results,'active_action_shortcuts':active}))
window.close();engine.deleteLater();app.processEvents()
'''


class TextMenuPolicyTests(unittest.TestCase):
    def test_windows_basic_configuration_is_idempotent_and_preserves_imports(self):
        env = {'QT_QUICK_CONTROLS_STYLE': 'Basic', 'QML_IMPORT_PATH': 'owned-a' + os.pathsep + 'owned-b'}
        self.assertTrue(configure(env, project_root=ROOT, platform='win32'))
        first = dict(env)
        self.assertTrue(configure(env, project_root=ROOT, platform='win32'))
        self.assertEqual(env, first)
        self.assertEqual(env['QT_QUICK_CONTROLS_STYLE'], 'GGControls')
        self.assertEqual(env['QT_QUICK_CONTROLS_FALLBACK_STYLE'], 'Basic')
        self.assertEqual(env['QML_IMPORT_PATH'].split(os.pathsep), [str(ROOT/'qml/styles'), 'owned-a', 'owned-b'])

    def test_explicit_other_style_and_other_platform_keep_their_configuration(self):
        for env, platform in [({'QT_QUICK_CONTROLS_STYLE': 'Fusion'}, 'win32'),
                              ({'QT_QUICK_CONTROLS_STYLE': 'Basic'}, 'linux')]:
            original = dict(env)
            self.assertFalse(configure(env, project_root=ROOT, platform=platform))
            self.assertEqual(env, original)

    def probe(self, style, scratch):
        env = dict(os.environ, QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software',
                   QSG_RHI_BACKEND='software', QML_DISABLE_DISK_CACHE='1',
                   QT_QUICK_CONTROLS_STYLE=style, GG_MENU_PROBE_STYLE=style,
                   TEMP=str(scratch), TMP=str(scratch))
        result = subprocess.run([sys.executable, '-X', 'utf8', '-B', '-c', PROBE],
                                cwd=ROOT, env=env, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, (result.stdout+result.stderr).decode('utf-8', errors='replace'))
        return json.loads(result.stdout)

    def test_real_menus_preserve_basic_geometry_and_all_editor_actions(self):
        with tempfile.TemporaryDirectory(prefix='gg-text-menu-') as name:
            with ArtifactBudget(Path(name)) as budget:
                original = self.probe('Basic', budget.path)
                current = self.probe('GGControls', budget.path)
                self.assertEqual(current['geometry'], original['geometry'])
                self.assertEqual(len(current['results']), 3)
                self.assertEqual(current['active_action_shortcuts'], [])
                budget.check_budget()


if __name__ == '__main__':
    unittest.main()
