"""Installed SETTINGS theme/symbol rendering; no native input or user-state I/O."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import time
import unittest

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
os.environ.setdefault('QT_QUICK_BACKEND','software')
os.environ.setdefault('QT_QUICK_CONTROLS_STYLE','Basic')
os.environ.setdefault('QML_DISABLE_DISK_CACHE','1')

from PySide6.QtCore import QCoreApplication, QEvent, QObject, QUrl, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QImage, QPainter, QTextLayout
from PySide6.QtQml import QQmlComponent, QQmlEngine, QQmlExpression, qmlContext
from PySide6.QtQuick import QQuickItem

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT/'config/gg-palette.json').read_text(encoding='utf-8'))
# Filtered saved-theme metadata observed for this requirement. These fixtures
# contain only names and presentation tokens, with no user geometry/buffers.
TOKENS = dict(canvas='#121212',surface='#161616',frameBorder='#6a6a6a',accent='#8a8a8a',frameRadius=4)
THEMES = {'obsidian-ledger':dict(name='Obsidian / Ledger',tokens=dict(TOKENS)),
          'square-darker':dict(name='square-darker',tokens=dict(TOKENS))}


def contrast(a,b):
    def lum(s):
        c=QColor(s)
        values=[c.redF(),c.greenF(),c.blueF()]
        values=[v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in values]
        return sum(v*w for v,w in zip(values,(.2126,.7152,.0722)))
    low,high=sorted((lum(a),lum(b)))
    return (high+.05)/(low+.05)


def block(source,name):
    match=re.search(r'(?m)^    function '+re.escape(name)+r'\(',source)
    if not match: raise AssertionError(name)
    start=source.index('{',match.end());cursor=start+1;depth=1
    while depth:
        char=source[cursor]
        if char in "\"'":
            quote=char;cursor+=1
            while source[cursor]!=quote:
                cursor+=2 if source[cursor]=='\\' else 1
        elif source.startswith('//',cursor):cursor=source.index('\n',cursor)
        elif char=='{':depth+=1
        elif char=='}':depth-=1
        cursor+=1
    return source[match.start():cursor]


class SettingsThemeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QGuiApplication.instance() or QGuiApplication([])
        if os.name=='nt':
            for name in ('consola.ttf','consolab.ttf','seguisym.ttf'):
                QFontDatabase.addApplicationFont(str(Path(os.environ.get('SystemRoot','C:/Windows'))/'Fonts'/name))
        family='Consolas' if os.name=='nt' else 'DejaVu Sans Mono'
        QFont.insertSubstitution('monospace',family)
        cls.app.setFont(QFont(family))

    def setUp(self):
        self.engine=QQmlEngine();self.warnings=[]
        self.engine.warnings.connect(lambda rows:self.warnings.extend(r.toString() for r in rows))
        main=(ROOT/'qml/Main.qml').read_text(encoding='utf-8')
        funcs='\n'.join(block(main,n) for n in ('visualThemeObject','applyVisualThemeTokens'))
        qml='''import QtQuick
import COMPONENTS as GG
Window {
 id:root;width:1060;height:880;visible:true
 property string visualThemeId:"obsidian-ledger"
 property var visualLayoutData:THEMES
 property color canvas:GG.GGTheme.canvas
 property color surface:GG.GGTheme.panel
 property color cyan:GG.GGTheme.accent
 property color frameBorder:GG.GGTheme.edge
 property int frameRadius:4
 onCyanChanged:GG.GGTheme.legacyAccent=cyan
 color:canvas
 FUNCS
 function theme(key){visualThemeId=key;applyVisualThemeTokens(visualLayoutData)}
 property string roleJson:JSON.stringify((function(){var roles={bright:GG.GGTheme.bright,text:GG.GGTheme.text,
   muted:GG.GGTheme.muted,dim:GG.GGTheme.dim,accent:GG.GGTheme.accent,
   positive:GG.GGTheme.positive,negative:GG.GGTheme.negative,warning:GG.GGTheme.warning,
   info:GG.GGTheme.info,purple:GG.GGTheme.purple,selected:GG.GGTheme.selected,
   line:GG.GGTheme.line,canvas:GG.GGTheme.canvas,panel:GG.GGTheme.panel,raised:GG.GGTheme.raised};
   for(var key in roles)roles[key]=String(roles[key]);return roles})())
 GG.GGText {objectName:"themeCaption";x:20;y:10;text:root.visualThemeId;color:GG.GGTheme.bright;font.pixelSize:14}
 GG.SettingsAppearanceModule {id:appearance;objectName:"appearance";x:20;y:42;width:490;height:implicitHeight;frameBorder:root.frameBorder}
 GG.VisualProfilesModule {id:profiles;objectName:"profiles";x:545;y:42;width:490;height:implicitHeight;
   themeId:root.visualThemeId;themesJson:'ROWS';profilesJson:'[{"id":"standard","name":"Standard"}]'
   onThemeRequested:function(value){root.theme(value)}}
 GG.GgButton {id:plain;objectName:"plain";x:545;y:450;width:140;text:"Normal"}
 GG.GgButton {id:chosen;objectName:"chosen";x:695;y:450;width:140;text:"Aktivt val";checkable:true;checked:true}
 GG.GgButton {id:disabledButton;objectName:"disabled";x:845;y:450;width:140;text:"Avstängd";enabled:false}
 GG.GgField {id:field;objectName:"field";x:545;y:495;width:440;text:"Åäö · ✓ ● ▶ + −"}
 GG.GGText {id:selectable;objectName:"selectable";x:545;y:540;width:450;height:25;text:"Markerad text · Åäö ✓";font.family:"monospace";font.pixelSize:12}
 GG.SettingsChatModule {objectName:"chat";x:545;y:590;width:490;height:implicitHeight;engineTarget:"GPT_TUI"}
 GG.SettingsPopup {objectName:"motionPopup";x:20;y:700;width:490;height:160;page:"PROFILES";reducedMotion:true;visualThemeId:root.visualThemeId;visualThemesJson:'ROWS'}
 Component.onCompleted:root.theme("obsidian-ledger")
}'''.replace('COMPONENTS',json.dumps((ROOT/'qml/components').as_uri()))
        rows=json.dumps([dict(id=k,name=v['name']) for k,v in THEMES.items()])
        qml=qml.replace('THEMES',json.dumps({'themes':THEMES})).replace('FUNCS',funcs).replace('ROWS',rows)
        self.component=QQmlComponent(self.engine)
        self.component.setData(qml.encode(),QUrl.fromLocalFile(str(ROOT/'qml/ThemeQa.qml')))
        self.assertTrue(self.component.isReady(),[r.toString() for r in self.component.errors()])
        self.window=self.component.create()
        self.assertIsNotNone(self.window,[r.toString() for r in self.component.errors()])
        self.pump()

    def tearDown(self):
        self.window.setVisible(False);self.window.deleteLater()
        QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
        self.engine.deleteLater()
        QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
        self.app.processEvents()
        self.assertFalse(self.warnings,self.warnings)

    def pump(self,seconds=.04):
        end=time.monotonic()+seconds
        while time.monotonic()<end:self.app.processEvents()

    def js(self,obj,code):
        expr=QQmlExpression(qmlContext(obj),obj,code);result=expr.evaluate()
        self.assertFalse(expr.hasError(),expr.error().toString());self.app.processEvents()
        return result[0] if isinstance(result,tuple) and len(result)==2 and isinstance(result[1],bool) else result

    def items(self,parent):
        pending=[parent] if isinstance(parent,QQuickItem) else [parent.contentItem()]
        seen=set();rows=[]
        while pending:
            item=pending.pop()
            if id(item) in seen:continue
            seen.add(id(item));rows.append(item)
            self.assertLess(len(seen),8192)
            pending.extend(item.childItems())
        return rows

    def item(self,name,parent=None):
        scope=parent or self.window
        result=next((x for x in self.items(scope) if x.objectName()==name),None)
        if result is None:result=scope.findChild(QObject,name)
        self.assertIsNotNone(result,name);return result

    def native(self,parent):
        return self.item('ggNativeText',parent)

    def set_theme(self,key):self.js(self.window,'theme('+json.dumps(key)+')');self.pump()

    def test_real_saved_theme_tokens_apply_and_both_render_without_recoloring(self):
        images=[]
        for key in THEMES:
            with self.subTest(theme=key):
                self.set_theme(key)
                for prop in ('canvas','surface','frameBorder','cyan'):
                    token={'cyan':'accent'}.get(prop,prop)
                    self.assertEqual(self.window.property(prop).name(),TOKENS[token])
                self.assertEqual(self.window.property('frameRadius'),4)
                appearance=self.item('appearance')
                default_cell=next(x for x in self.items(appearance) if x.objectName()=='appearanceRoleSwatch' and x.property('chosen'))
                self.assertEqual(default_cell.property('modelData'),'#87af87')
                self.assertEqual(self.native(default_cell).property('color').name(),'#000000')
                image=self.window.grabWindow();self.assertFalse(image.isNull())
                self.assertEqual(image.pixelColor(4,4).name(),TOKENS['canvas'])
                self.assertEqual(self.js(self.item('profiles'),'themeId'),key)
                buttons=[x for x in self.items(self.item('profiles')) if x.property('text')==THEMES[key]['name'] and x.property('checkable') is True]
                self.assertEqual(len(buttons),1);self.assertTrue(buttons[0].property('checked'))
                images.append(image)
        # Both saved palettes are identical. The uncustomized appearance render
        # must therefore be pixel-identical; a second name is not a light theme.
        self.assertEqual(images[0].copy(18,40,500,630),images[1].copy(18,40,500,630))
        contact=os.environ.get('GG_SETTINGS_THEME_CONTACT')
        if contact:
            output=QImage(1060,880*2,QImage.Format_ARGB32);output.fill(QColor('black'))
            painter=QPainter(output)
            for n,image in enumerate(images):painter.drawImage(0,n*880,image)
            painter.end();self.assertTrue(output.save(contact))

    def test_actual_text_focus_and_selection_colors_across_both_saved_palettes(self):
        for key in THEMES:
            with self.subTest(theme=key):
                self.set_theme(key)
                roles=json.loads(self.window.property('roleJson'))
                for foreground in ('bright','text','muted','dim','accent','positive','negative','warning','info','purple'):
                    # The actual dim captions and unselected engine choices
                    # use panel/canvas. Raised selected labels use bright/text.
                    backgrounds=('panel','canvas') if foreground=='dim' else ('panel','canvas','raised')
                    for background in backgrounds:
                        self.assertGreaterEqual(contrast(roles[foreground],roles[background]),4.5,(foreground,background))
                chosen=self.item('chosen');normal=self.item('plain')
                self.assertTrue(self.native(chosen).property('font').bold())
                self.assertFalse(self.native(normal).property('font').bold())
                self.assertGreaterEqual(contrast(self.native(chosen).property('color').name(),roles['raised']),4.5)
                field=self.item('field');field.forceActiveFocus(Qt.TabFocusReason)
                self.assertTrue(field.hasActiveFocus())
                self.assertGreaterEqual(contrast(self.js(field,'background.border.color').name(),roles['canvas']),3)
                self.js(field,'selectAll()')
                self.assertEqual(field.property('selectedText'),field.property('text'))
                self.assertGreaterEqual(contrast(field.property('selectedTextColor').name(),field.property('selectionColor').name()),4.5)
                selectable=self.item('selectable');self.js(selectable,'selectAll()')
                editor=self.item('ggTransientTextSelection',selectable)
                self.assertGreaterEqual(contrast(editor.property('selectedTextColor').name(),editor.property('selectionColor').name()),4.5)
                self.assertEqual(selectable.property('selectedText'),selectable.property('text'))
                self.assertFalse(self.item('disabled').isEnabled())
                self.assertAlmostEqual(self.item('disabled').property('opacity'),.42)

    def test_all64_real_selected_swatch_symbols_have_readable_ink(self):
        appearance=self.item('appearance');cells=[x for x in self.items(appearance) if x.objectName()=='appearanceRoleSwatch']
        self.assertEqual(len(cells),64)
        cells.sort(key=lambda x:x.property('index'))
        minimum=(100,None)
        for key in THEMES:
            self.set_theme(key)
            for index,color in enumerate(DATA['colors']):
                with self.subTest(theme=key,color=color):
                    self.js(appearance,'paletteRoles=({positive:'+json.dumps(color)+'})')
                    cell=cells[index];self.assertTrue(cell.property('chosen'))
                    fills=[x for x in cell.childItems() if isinstance(x.property('color'),QColor) and not x.objectName()]
                    self.assertTrue(any(x.property('color').name()==color for x in fills),color)
                    glyph=self.native(cell);self.assertEqual(glyph.property('text'),'✓')
                    ink=glyph.property('color').name();ratio=contrast(ink,color)
                    if ratio<minimum[0]:minimum=ratio,color
                    self.assertGreaterEqual(ratio,4.5,(color,ink,ratio))
        print('64-swatch ink minimum:',round(minimum[0],4),minimum[1])

    def test_actual_settings_glyphs_shape_and_active_choices_survive_motion_off(self):
        seen=set()
        for key in THEMES:
            self.set_theme(key)
            for item in self.items(self.window):
                if item.objectName()!='ggNativeText' or not item.isVisible():continue
                text=item.property('text')
                if not isinstance(text,str) or not text:continue
                # The native text already carries the installed component's
                # font and Qt resolves fallback runs, including symbol fonts.
                layout=QTextLayout(text,item.property('font'));layout.beginLayout()
                while True:
                    line=layout.createLine()
                    if not line.isValid():break
                    line.setLineWidth(4096)
                layout.endLayout()
                runs=layout.glyphRuns();self.assertTrue(runs,text)
                self.assertTrue(all(index!=0 for run in runs for index in run.glyphIndexes()),text)
                seen.update(ch for ch in text if ord(ch)>127)
            popup=self.item('motionPopup');self.assertTrue(popup.property('reducedMotion'))
            self.js(popup,'sidebarCollapsed=!sidebarCollapsed');self.pump(.02)
            animation=self.item('settingsSidebarWidthAnimation',popup)
            self.assertFalse(animation.property('running'))
            buttons=[x for x in self.items(popup) if x.property('text')==THEMES[key]['name'] and x.property('checkable') is True]
            self.assertEqual(len(buttons),1);self.assertTrue(buttons[0].property('checked'))
            self.assertTrue(self.native(buttons[0]).property('font').bold())
            self.assertGreaterEqual(contrast(self.native(buttons[0]).property('color').name(),DATA['roles']['raised']),4.5)
            self.assertTrue(self.item('chosen').property('checked'))
        self.assertTrue(set('Åäö✓●·')<=seen,seen)
        print('Visible native SETTINGS non-ASCII glyphs shaped:', ''.join(sorted(seen)))


if __name__=='__main__':unittest.main(verbosity=2)
