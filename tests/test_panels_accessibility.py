"""Installed FLOW and companion panels: owned offscreen Qt, typed offline peers."""
from __future__ import annotations
from contextlib import ExitStack
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
os.environ.setdefault('QT_QUICK_BACKEND','software')
os.environ.setdefault('QT_QUICK_CONTROLS_STYLE','Basic')
os.environ.setdefault('QML_DISABLE_DISK_CACHE','1')

from PySide6.QtCore import QCoreApplication,QEvent,QObject,QPointF,QUrl,Qt,Signal,Slot
from PySide6.QtGui import QFont,QFontDatabase,QKeyEvent
from PySide6.QtQml import QQmlComponent,QQmlEngine,QQmlExpression,qmlContext
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from backend.flow_ui_bridge import FlowUiBridge
from backend.test_artifact_budget import ArtifactBudget
from tests.test_floating_panel_focus import main_function
from tests.test_settings_theme import THEMES,TOKENS,contrast

ROOT=Path(__file__).resolve().parents[1]
ROLES=('planner','worker','reviewer','integrator')


class OwnedService:
    """No runtime, storage, providers or action methods; UI-shaped data only."""
    def __init__(self):
        self.calls=[]
        self.config=dict(max_inflight=2,max_calls=5,deadline_s=60,timeout_s=2,retries=0,
                         roles={r:dict(provider='codex',model='owned-'+r) for r in ROLES})
    def status(self):
        return dict(run=dict(id='owned-ui-run',state='READY',config=self.config),
                    config=self.config,counts=dict(total=2,running=0,completed=0),execution={},recent_runs=[])
    def configure(self,value):
        self.calls.append(('configure',value));self.config=value;return self.status()
    def jobs(self,cursor,limit,state):
        return dict(items=[dict(id='owned-'+str(n),key='Owned item '+str(n),role='worker',state='READY') for n in range(2)])
    def detail(self,key):
        self.calls.append(('detail',key))
        return dict(job=dict(id=key,key=key,state='READY',prompt='Owned explanatory text',
            dependency_status=dict(total=1,unsatisfied=1),
            dependencies=dict(jobs=[dict(id='owned-prerequisite',key='Owned prerequisite',requirement=dict(description='Owned evidence'),verification=dict(reason='Waiting'))])))
    def dependencies(self,*args):
        return dict(jobs=[dict(id='owned-prerequisite',key='Owned prerequisite',requirement=dict(description='Owned evidence'),verification=dict(reason='Waiting'))])
    def events(self,*args):return dict(items=[])
    def close(self):pass


class OwnedHost(QObject):
    flowTuiChanged=Signal(str)
    omniStatusUpdated=Signal(str)
    cryptoStatusUpdated=Signal(str)
    def __init__(self):
        super().__init__();self.service=OwnedService();self.calls=[]
        self.bridge=FlowUiBridge(self,self.flowTuiChanged.emit,factory=lambda:self.service)
        chain='eip155:1';account=dict(id='owned-watch',chain_id=chain,label='Owned watch',address='0x'+'1'*40)
        self.wallet=dict(assets=[dict(id='owned-asset',chain_id=chain,symbol='OWN',name='Owned asset',namespace='native',reference='ETH')],
            accounts=[account],networks=[dict(id=chain,name='Owned network',family='evm')],wallet_transfers=[],ui_operation={},
            wallet_overview=dict(accounts=[account],networks=[dict(id=chain,name='Owned network',family='evm')],local_wallets=[],events=[],
                summary=dict(account_count=1,network_count=1,known_value_usd='2',unpriced_count=0),
                rows=[dict(id='owned-position',account_id=account['id'],asset_id='owned-asset',chain_id=chain,symbol='OWN',name='Owned asset',
                    network='Owned network',label='Owned watch',address=account['address'],quantity='1',atomic='1000000000',price_usd=2,
                    value_usd='2',price_state='CURRENT',balance_state='VERIFIED_READ',balance_current=True,scope='PUBLIC',signer_state='WATCH_ONLY')]))
    @Slot(result=str)
    def flowTuiStatus(self):return self.bridge.refresh()
    @Slot(str,result=str)
    def flowTuiConfigure(self,raw):return self.bridge.request_json('configure',raw,dict)
    @Slot(str,int,str,result=str)
    def flowTuiJobs(self,cursor,limit,state):return self.bridge.request('jobs',cursor,limit,state)
    @Slot(str,result=str)
    def flowTuiJobDetail(self,key):return self.bridge.request('detail',key)
    @Slot(str,str,int,bool,result=str)
    def flowTuiDependencies(self,key,cursor,limit,blocking):return self.bridge.request('dependencies',key,cursor,limit,blocking)
    @Slot(str,str,int,result=str)
    def flowTuiEvents(self,key,cursor,limit):return self.bridge.request('events',key,cursor,limit)
    @Slot(result=str)
    def cryptoStatus(self):return '{}'
    @Slot(result=str)
    def omniStatus(self):return json.dumps(self.wallet)
    @Slot(result=str)
    def explorerStatus(self):return json.dumps(dict(rows=[],networks=[],settings=dict(paused=True),needs_refresh=False))
    @Slot(str,str,result=str)
    def omniAction(self,name,raw):
        self.calls.append((name,json.loads(raw)));return json.dumps(self.wallet)


class PanelAccessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.contexts=ExitStack();cls.addClassCleanup(cls.contexts.close)
        outer=cls.contexts.enter_context(tempfile.TemporaryDirectory(prefix='gg-panel-access-'))
        cls.budget=cls.contexts.enter_context(ArtifactBudget(Path(outer)))
        cls.app=QApplication.instance() or QApplication([])
        assert cls.app.platformName()=='offscreen'
        if os.name=='nt':
            for name in ('consola.ttf','consolab.ttf','seguisym.ttf'):
                QFontDatabase.addApplicationFont(str(Path(os.environ.get('SystemRoot','C:/Windows'))/'Fonts'/name))
        family='Consolas' if os.name=='nt' else 'DejaVu Sans Mono'
        QFont.insertSubstitution('monospace',family);cls.app.setFont(QFont(family))

    def setUp(self):
        self.host=OwnedHost();self.engine=QQmlEngine();self.warnings=[]
        self.engine.warnings.connect(lambda rows:self.warnings.extend(x.toString() for x in rows))
        self.engine.rootContext().setContextProperty('ownedHost',self.host)
        main=(ROOT/'qml/Main.qml').read_text(encoding='utf-8')
        funcs='\n'.join(main_function(main,n) for n in ('visualThemeObject','applyVisualThemeTokens'))
        source='''import QtQuick
import "components" as GG
Window {
 id:root;width:1060;height:1040;visible:true
 property string mode:"FLOW"
 property bool reducedMotion:true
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
 property string rolesJson:JSON.stringify({panel:String(GG.GGTheme.panel),canvas:String(GG.GGTheme.canvas),text:String(GG.GGTheme.text),muted:String(GG.GGTheme.muted),dim:String(GG.GGTheme.dim),accent:String(GG.GGTheme.accent)})
 GG.FlowTuiHole {id:flow;objectName:"flow";width:parent.width;height:parent.height;visible:root.mode==="FLOW";surfaceHost:ownedHost}
 GG.CommandPalette {id:commands;objectName:"commands";width:parent.width;height:parent.height;visible:root.mode==="COMMAND";commands:[
  {id:"package.inspect.owned",label:"Förkontrollera paket: gg-blender-reference-workflow",category:"Paketläsning",description:"Läs deklarerade paket och sparade baselines på begäran."},
  {id:"code.toggleLiveFeedback",label:"Växla löpande kodkontroll",keybinding:"Ctrl+Shift+L",description:"Slå på eller pausa befintlig löpande analys."}]
 }
 GG.WalletPopup {id:wallet;objectName:"wallet";x:6;y:30;visualWidth:328;visualHeight:600;visible:root.mode==="WALLET";surfaceHost:ownedHost}
 GG.WalletActions {id:wideActions;objectName:"wideActions";width:parent.width;height:parent.height-20;visible:root.mode==="WALLET_WIDE";surfaceHost:ownedHost;state:JSON.parse(ownedHost.omniStatus())}
 TextInput {id:outside;objectName:"outside";x:10;y:parent.height-5;width:80;height:5;text:"outside"}
 Component.onCompleted:root.theme("obsidian-ledger")
}'''.replace('THEMES',json.dumps(dict(themes=THEMES))).replace('FUNCS',funcs)
        self.component=QQmlComponent(self.engine)
        self.component.setData(source.encode(),QUrl.fromLocalFile(str(ROOT/'qml/PanelAccessFixture.qml')))
        self.assertTrue(self.component.isReady(),[str(e) for e in self.component.errors()])
        self.window=self.component.create();self.assertIsNotNone(self.window,[str(e) for e in self.component.errors()])
        self.pump();self.assertFalse(self.warnings,self.warnings)

    def tearDown(self):
        self.host.bridge.close()
        self.window.setVisible(False);self.window.close();self.window.deleteLater()
        QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
        self.engine.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
        self.host.deleteLater();QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
        self.app.processEvents();self.budget.check_budget();self.assertFalse(self.warnings,self.warnings)

    def pump(self,seconds=.045):
        end=time.monotonic()+seconds
        while time.monotonic()<end:self.app.processEvents()
    def js(self,obj,source):
        call=QQmlExpression(qmlContext(obj),obj,source);value=call.evaluate()
        self.assertFalse(call.hasError(),call.error().toString());self.app.processEvents()
        if isinstance(value,tuple):value=value[0]
        return value.toVariant() if hasattr(value,'toVariant') else value
    def items(self,owner=None):
        root=owner or self.window.contentItem();stack=[root];seen=set();rows=[]
        while stack:
            item=stack.pop()
            if id(item) in seen:continue
            seen.add(id(item));rows.append(item);stack.extend(item.childItems())
            self.assertLess(len(seen),8192)
        return rows
    def item(self,name,owner=None):
        row=next((x for x in self.items(owner) if x.objectName()==name),None)
        self.assertIsNotNone(row,name);return row
    def text_button(self,label,owner=None):
        row=next((x for x in self.items(owner) if x.property('text')==label and x.metaObject().indexOfSignal('clicked()')>=0),None)
        self.assertIsNotNone(row,label);return row
    def key(self,item,key,modifier=Qt.NoModifier):
        item.forceActiveFocus(Qt.TabFocusReason);self.pump();self.assertTrue(item.hasActiveFocus())
        QTest.keyClick(self.window,key,modifier);self.pump()
    def mode(self,key,width=1060):
        self.window.setProperty('mode',key);self.window.setWidth(width);self.pump()
    def theme(self,key):self.js(self.window,'theme('+json.dumps(key)+')');self.pump()
    def rect(self,item,owner):
        point=item.mapToItem(owner,QPointF(0,0));return (round(point.x(),3),round(point.y(),3),round(item.width(),3),round(item.height(),3))
    def fit(self,item,owner):
        x,y,w,h=self.rect(item,owner)
        self.assertGreater(w,0,(item.objectName(),x,y,w,h));self.assertGreaterEqual(x,-.1)
        self.assertLessEqual(x+w,owner.width()+.1,(item.objectName(),x,y,w,h,owner.width()))
    def border(self,item):return self.js(item,'background.border.color').name()

    def test_flow_role_models_use_actual_typed_qobject_bridge_and_tab_order(self):
        self.window.setWidth(340);self.pump()
        flow=self.item('flow');button=self.text_button('Modeller / budget',flow)
        self.key(button,Qt.Key_Space);self.assertTrue(flow.property('showConfig'))
        self.assertEqual(button.property('checked'),True)
        values={r:'owned-keyboard-'+r for r in ROLES}
        for index,role in enumerate(ROLES):
            field=self.item('flowModel_'+role)
            self.assertEqual(field.property('text'),'owned-'+role)
            field.forceActiveFocus(Qt.TabFocusReason);self.js(field,'selectAll()')
            for char in values[role]:QTest.keyClick(self.window,Qt.Key(ord(char.upper())))
            QTest.keyClick(self.window,Qt.Key_Tab);self.pump()
            self.assertEqual(field.property('text'),values[role])
            if index<3:self.assertTrue(self.item('flowModel_'+ROLES[index+1]).hasActiveFocus())
            self.assertIn('Codex-modell',self.js(field,'Accessible.name'))
        self.key(self.text_button('Spara för nästa körning',flow),Qt.Key_Space)
        self.assertEqual(len(self.host.service.calls),1)
        method,config=self.host.service.calls[0];self.assertEqual(method,'configure')
        self.assertEqual(config['roles'],{r:dict(provider='codex',model=values[r]) for r in ROLES})
        self.assertEqual(config['max_calls'],5)
        self.assertFalse(self.host.bridge._timer.isActive())

    def test_flow_buttons_show_keyboard_focus_and_static_checked_choice(self):
        flow=self.item('flow');button=self.text_button('Modeller / budget',flow)
        self.item('outside').forceActiveFocus();self.pump();plain=self.border(button)
        for theme in THEMES:
            self.theme(theme);button.forceActiveFocus(Qt.TabFocusReason);self.pump()
            self.assertNotEqual(self.border(button),plain,'keyboard focus must be visible before selection')
            if not flow.property('showConfig'):self.key(button,Qt.Key_Space)
            self.item('outside').forceActiveFocus();self.pump()
            selected=self.border(button);self.assertTrue(button.property('checked'))
            self.assertNotEqual(selected,plain)
            self.window.setProperty('reducedMotion',False);self.pump();self.assertEqual(self.border(button),selected)
            self.window.setProperty('reducedMotion',True);self.pump();self.assertEqual(self.border(button),selected)

    def test_flow_job_and_prerequisite_lists_open_actual_rows_by_keyboard(self):
        flow=self.item('flow');listing=self.item('flowJobList')
        self.assertEqual(listing.property('count'),2)
        self.assertTrue(listing.property('activeFocusOnTab'))
        self.key(listing,Qt.Key_Down);self.key(listing,Qt.Key_Return)
        self.assertEqual(flow.property('selectedJob'),'owned-1')
        self.assertEqual(self.host.service.calls[-1],('detail','owned-1'))
        dependencies=self.item('flowDependencyList');self.assertEqual(dependencies.property('count'),1)
        self.assertTrue(dependencies.property('activeFocusOnTab'))
        self.key(dependencies,Qt.Key_Space)
        self.assertEqual(flow.property('selectedJob'),'owned-prerequisite')
        self.assertEqual(self.host.service.calls[-1],('detail','owned-prerequisite'))
        row=self.js(listing,'currentItem');self.assertTrue(isinstance(row,QQuickItem))
        self.key(listing,Qt.Key_Home)
        current=self.js(listing,'currentItem')
        self.assertEqual(self.js(current,'border.color').name(),self.js(self.window,'GG.GGTheme.muted').name())

    def test_flow_actual_narrow_layout_keeps_role_and_budget_controls_inside(self):
        flow=self.item('flow');flow.setProperty('showConfig',True);self.pump()
        for width in (340,520,1060):
            self.window.setWidth(width);self.pump()
            for name in ('flowModel_planner','flowModel_worker','flowModel_reviewer','flowModel_integrator','flowMaxInflight','flowMaxCalls','flowDeadline','flowTimeout','flowRetries','flowRecentRuns','flowTuiPrompt','flowNextPage'):
                control=self.item(name);self.fit(control,flow)
                if name.startswith('flowModel_'):self.assertGreaterEqual(control.width(),110)
            for label in ('Modeller / budget','Plan','Spara för nästa körning'):
                self.fit(self.text_button(label,flow),flow)
            image=self.window.grabWindow();self.assertFalse(image.isNull())

    def test_commands_and_quick_open_narrow_results_do_not_overlap_shortcuts(self):
        self.mode('COMMAND',340);commands=self.item('commands');emitted=[]
        commands.commandRequested.connect(emitted.append)
        for theme in THEMES:
            self.theme(theme)
            for title in ('COMMAND PALETTE','QUICK OPEN'):
                commands.setProperty('title',title)
                labels=[x for x in self.items(commands) if x.property('colorKey')=='ui.CommandPalette.2']
                shortcuts=[x for x in self.items(commands) if x.property('colorKey')=='ui.CommandPalette.3']
                self.assertEqual(len(labels),2);self.assertEqual(len(shortcuts),2)
                for label in labels:
                    shortcut=next(x for x in shortcuts if x.parentItem()==label.parentItem())
                    self.assertLessEqual(label.x()+label.width()+7.9,shortcut.x())
                    self.fit(label,label.parentItem());self.fit(shortcut,shortcut.parentItem())
                field=self.item('commandPaletteField');self.key(field,Qt.Key_Down);self.key(field,Qt.Key_Return)
                self.assertEqual(emitted[-1],'code.toggleLiveFeedback')
                self.key(field,Qt.Key_Up);self.key(field,Qt.Key_Return)
                self.assertEqual(emitted[-1],'package.inspect.owned')
                self.assertFalse(self.window.grabWindow().isNull())

    def test_wallet_row_focus_is_visible_and_space_uses_existing_safe_path(self):
        self.mode('WALLET',340);wallet=self.item('wallet')
        for theme in THEMES:
            self.theme(theme);self.host.calls.clear()
            overview=next(x for x in self.items(wallet) if x.property('compactPopup') is True)
            overview.setProperty('actionOpen',False);self.pump()
            row=self.item('walletAssetRow',overview)
            self.assertTrue(row.property('activeFocusOnTab'))
            self.item('outside').forceActiveFocus();self.pump();before=self.window.grabWindow()
            row.forceActiveFocus(Qt.TabFocusReason);self.pump();after=self.window.grabWindow()
            rect=self.rect(row,wallet);scene=row.mapToScene(QPointF(0,0))
            # Compare actual rendered row pixels in RAM. Focus must affect the row.
            crop=(int(scene.x()),int(scene.y()),int(rect[2]),int(rect[3]))
            self.assertNotEqual(before.copy(*crop),after.copy(*crop),'focused wallet row is invisible')
            QTest.keyClick(self.window,Qt.Key_Space);self.pump()
            self.assertTrue(overview.property('actionOpen'))
            self.assertEqual(self.host.calls,[('select_asset',dict(id='owned-asset'))])
            actions=self.item('walletActions',overview)
            self.assertEqual(actions.property('page'),'receive');self.assertFalse(actions.property('canPrepare'))

    def test_wallet_hidden_disabled_repeat_and_second_keys_cannot_reset_open_form(self):
        self.mode('WALLET',340);wallet=self.item('wallet')
        overview=next(x for x in self.items(wallet) if x.property('compactPopup') is True)
        actions=self.item('walletActions',overview)

        def direct(target,key,repeat=False):
            text=' ' if key==Qt.Key_Space else '\r'
            for kind in (QEvent.KeyPress,QEvent.KeyRelease):
                event=QKeyEvent(kind,key,Qt.NoModifier,text,repeat,1)
                QCoreApplication.sendEvent(target,event)
            self.pump()

        for key in (Qt.Key_Return,Qt.Key_Enter,Qt.Key_Space):
            overview.setProperty('actionOpen',False);self.pump()
            row=self.item('walletAssetRow',overview);self.host.calls.clear()
            # Exercise the actual semantic choose guard, including direct
            # delivery to a stale delegate rather than relying on Qt filtering.
            for owner,prop in ((row,'enabled'),(row,'visible'),(overview,'enabled'),(overview,'visible')):
                owner.setProperty(prop,False);self.pump()
                self.js(row,'root.choose(modelData,position)')
                direct(row,key)
                self.assertEqual(self.host.calls,[])
                self.assertFalse(overview.property('actionOpen'))
                owner.setProperty(prop,True);self.pump()
            row.forceActiveFocus(Qt.TabFocusReason);self.pump()
            direct(self.window,key,True)
            self.assertEqual(self.host.calls,[],'Auto-repeat cannot first activate a row')
            QTest.keyClick(self.window,key);self.pump()
            self.assertEqual(self.host.calls,[('select_asset',dict(id='owned-asset'))])
            self.assertTrue(overview.property('actionOpen'));self.assertFalse(row.isVisible())
            destination=self.item('walletReceiveAddress',actions)
            self.assertTrue(destination.isVisible() and destination.isEnabled())
            self.assertTrue(destination.hasActiveFocus(),'Visible readonly receive control must receive local focus')
            # Changes to the existing action form expose accidental open/reset
            # re-entry without preparing or sending any transaction.
            self.item('walletSendRecipient',actions).setProperty('text','owned-edit')
            self.item('walletSendAmount',actions).setProperty('text','13')
            actions.setProperty('baselineAtomic','owned-form-state')
            actions.setProperty('checks',17)
            for again in (Qt.Key_Return,Qt.Key_Enter,Qt.Key_Space):
                direct(self.window,again,True);direct(self.window,again)
                direct(row,again,True);direct(row,again)
                self.js(row,'root.choose(modelData,position)')
            self.assertEqual(self.host.calls,[('select_asset',dict(id='owned-asset'))])
            self.assertEqual(self.item('walletSendRecipient',actions).property('text'),'owned-edit')
            self.assertEqual(self.item('walletSendAmount',actions).property('text'),'13')
            self.assertEqual(actions.property('baselineAtomic'),'owned-form-state')
            self.assertEqual(actions.property('checks'),17)
            self.assertTrue(destination.hasActiveFocus())

    def test_wallet_existing_minimum_width_controls_and_static_tabs_both_saved_themes(self):
        self.mode('WALLET',340);wallet=self.item('wallet')
        for theme in THEMES:
            self.theme(theme)
            for width in (328,340,430):
                wallet.setProperty('visualWidth',width);self.pump()
                for name in ('walletAccountFilter','walletReceive','walletRefreshOverview','walletAssetSearch','walletNetworkFilter','walletTools','walletAssetsTab','walletActivityTab'):
                    self.fit(self.item(name,wallet),wallet)
                tab=self.item('walletAssetsTab',wallet);self.assertTrue(tab.property('checked'))
                # The checked underline is static; no transition is required.
                underline=[x for x in self.items(tab) if x.property('color')==self.js(self.window,'GG.GGTheme.accent') and x.height()==1 and x.isVisible()]
                self.assertTrue(underline)
                self.window.setProperty('reducedMotion',False);self.pump();self.assertTrue(tab.property('checked'))
                self.window.setProperty('reducedMotion',True);self.pump();self.assertTrue(tab.property('checked'))

    def wide_wallet(self,require_targets=True,account_count=2):
        from copy import deepcopy
        state=deepcopy(self.host.wallet)
        second=deepcopy(state['accounts'][0]);second.update(id='owned-watch-two',label='Owned second watch',address='owned-second-address')
        state['accounts'].append(second)
        for index in range(3,account_count+1):
            account=deepcopy(second);account.update(id='owned-watch-'+str(index),label='Owned watch '+str(index),address='owned-address-'+str(index))
            state['accounts'].append(account)
        state['wallet_overview']['accounts']=deepcopy(state['accounts'])
        asset=deepcopy(state['assets'][0]);asset.update(id='owned-asset-two',symbol='OWN2',name='Owned second asset',namespace='token',reference='owned-second-reference')
        state['assets'].append(asset)
        initial=deepcopy(state['wallet_overview']['rows'][0]);state['wallet_overview']['rows']=[]
        for account in state['accounts']:
            for asset in state['assets']:
                row=deepcopy(initial);row.update(id=account['id']+'-'+asset['id'],account_id=account['id'],asset_id=asset['id'],symbol=asset['symbol'],name=asset['name'],label=account['label'],address=account['address'])
                state['wallet_overview']['rows'].append(row)
        self.mode('WALLET_WIDE',1060);actions=self.item('wideActions');actions.setProperty('state',state)
        self.js(actions,"open('receive','owned-watch','owned-asset')");self.pump()
        self.assertTrue(actions.property('accountLaneVisible'))
        self.assertFalse(self.item('walletActionAccount',actions).isVisible(),'Wide selected-account selector must remain hidden')
        headers={x.property('accountTarget'):x for x in self.items(actions) if x.objectName()=='walletAccountHeader'}
        assets={(x.property('accountTarget'),x.property('assetTarget')):x for x in self.items(actions) if x.objectName()=='walletGroupedAsset'}
        if require_targets:self.assertEqual(len(headers),account_count)
        self.assertEqual(len(assets),account_count*2)
        return actions,headers,assets

    def test_wide_wallet_original_account_and_asset_targets_support_tab_keys_and_at(self):
        actions,headers,assets=self.wide_wallet()
        first=headers['owned-watch'];second=headers['owned-watch-two']
        self.assertTrue(first.property('activeFocusOnTab'));self.assertTrue(second.property('activeFocusOnTab'))
        first.forceActiveFocus(Qt.TabFocusReason);self.pump()
        for expected in (assets[('owned-watch','owned-asset')],assets[('owned-watch','owned-asset-two')]):
            QTest.keyClick(self.window,Qt.Key_Tab);self.pump();self.assertTrue(expected.hasActiveFocus())
        QTest.keyClick(self.window,Qt.Key_Tab);self.pump()
        self.assertEqual(self.window.activeFocusItem().property('text'),'＋ Lägg till tillgång')
        QTest.keyClick(self.window,Qt.Key_Tab);self.pump();self.assertTrue(second.hasActiveFocus())
        edge=self.item('walletAccountKeyboardFocus',second)
        self.assertEqual(self.js(edge,'border.width'),1)
        self.assertEqual(self.js(edge,'border.color').name(),self.js(self.window,'GG.GGTheme.bright').name())
        QTest.keyClick(self.window,Qt.Key_Space);self.pump();self.assertEqual(actions.property('accountId'),'owned-watch-two')
        self.key(first,Qt.Key_Return);self.assertEqual(actions.property('accountId'),'owned-watch')
        self.key(second,Qt.Key_Enter);self.assertEqual(actions.property('accountId'),'owned-watch-two')
        self.js(first,'Accessible.pressAction()');self.assertEqual(actions.property('accountId'),'owned-watch')
        target=assets[('owned-watch-two','owned-asset-two')]
        self.key(target,Qt.Key_Return)
        self.assertEqual((actions.property('accountId'),actions.property('assetId')),('owned-watch-two','owned-asset-two'))
        edge=self.item('walletAssetKeyboardFocus',target);self.assertEqual(self.js(edge,'border.width'),1)
        self.assertEqual(self.js(edge,'border.color').name(),self.js(self.window,'GG.GGTheme.bright').name())
        self.key(assets[('owned-watch','owned-asset')],Qt.Key_Space)
        self.assertEqual((actions.property('accountId'),actions.property('assetId')),('owned-watch','owned-asset'))
        self.key(target,Qt.Key_Enter)
        self.assertEqual((actions.property('accountId'),actions.property('assetId')),('owned-watch-two','owned-asset-two'))
        self.js(assets[('owned-watch','owned-asset')],'Accessible.pressAction()')
        self.assertEqual((actions.property('accountId'),actions.property('assetId')),('owned-watch','owned-asset'))
        for item in (first,target):
            self.assertEqual(self.js(item,'Accessible.role'),self.js(item,'Accessible.Button'))
            self.assertIn('Välj',self.js(item,'Accessible.name'))
        self.assertEqual(self.host.calls,[],'Local account/asset choice must not dispatch a wallet operation')

    def test_wide_wallet_account_and_asset_selection_rejects_hidden_disabled_review_and_repeat(self):
        actions,headers,assets=self.wide_wallet()
        targets=(headers['owned-watch-two'],assets[('owned-watch-two','owned-asset-two')])
        for target in targets:
            actions.setProperty('accountId','owned-watch');actions.setProperty('assetId','owned-asset')
            self.item('walletSendRecipient',actions).setProperty('text','owned-edit')
            self.item('walletSendAmount',actions).setProperty('text','13');actions.setProperty('baselineAtomic','owned-sentinel')
            def unchanged():
                self.assertEqual((actions.property('accountId'),actions.property('assetId')),('owned-watch','owned-asset'))
                self.assertEqual(self.item('walletSendRecipient',actions).property('text'),'owned-edit')
                self.assertEqual(self.item('walletSendAmount',actions).property('text'),'13')
                self.assertEqual(actions.property('baselineAtomic'),'owned-sentinel')
            def attempts():
                self.js(target,'activateSelection()');self.js(target,'Accessible.pressAction()')
                for key in (Qt.Key_Return,Qt.Key_Enter,Qt.Key_Space):
                    event=QKeyEvent(QEvent.KeyPress,key,Qt.NoModifier,' ' if key==Qt.Key_Space else '\r',False,1)
                    QCoreApplication.sendEvent(target,event)
                self.pump();unchanged()
            for owner,prop in ((target,'visible'),(target,'enabled'),(actions,'visible'),(actions,'enabled')):
                owner.setProperty(prop,False);self.pump();attempts();owner.setProperty(prop,True);self.pump()
            actions.setProperty('page','review');self.pump();self.assertFalse(target.isEnabled());attempts()
            actions.setProperty('page','receive');self.pump()
            state=self.js(actions,'JSON.parse(JSON.stringify(state))');state['ui_operation']={'state':'running'}
            actions.setProperty('state',state);self.pump();self.assertFalse(target.isEnabled());attempts()
            state['ui_operation']={};actions.setProperty('state',state);self.pump()
            target.forceActiveFocus(Qt.TabFocusReason);self.pump()
            for key in (Qt.Key_Return,Qt.Key_Enter,Qt.Key_Space):
                for kind in (QEvent.KeyPress,QEvent.KeyRelease):
                    event=QKeyEvent(kind,key,Qt.NoModifier,' ' if key==Qt.Key_Space else '\r',True,1)
                    QCoreApplication.sendEvent(self.window,event)
                self.pump();unchanged()
        self.assertEqual(self.host.calls,[])

    def test_wide_wallet_tab_reveals_below_viewport_account_and_asset_without_animation(self):
        self.window.setHeight(480)
        actions,headers,assets=self.wide_wallet(account_count=6)
        lane=self.item('walletAccountLane',actions)
        lane.setProperty('contentY',0);self.pump()
        first=min(headers.values(),key=lambda item:self.rect(item,lane)[1])
        last=max(headers.values(),key=lambda item:self.rect(item,lane)[1])
        target_account=last.property('accountTarget');asset=assets[(target_account,'owned-asset-two')]
        self.assertGreater(lane.property('contentHeight'),lane.height()*3)
        self.assertGreater(self.rect(last,lane)[1],lane.height(),'Target must start below the actual clipped viewport')
        first.forceActiveFocus(Qt.TabFocusReason);self.pump()
        def tab_to(target,key=Qt.Key_Tab):
            for _ in range(48):
                if target.hasActiveFocus():break
                QTest.keyClick(self.window,key);self.pump(.015)
            self.assertTrue(target.hasActiveFocus(),'Bounded actual Qt Tab route did not reach target')
            x,y,width,height=self.rect(target,lane)
            self.assertGreaterEqual(x,-.1)
            self.assertLessEqual(x+width,lane.width()+.1)
            self.assertGreaterEqual(y,-.1,(target.objectName(),y,height,lane.height(),lane.property('contentY')))
            self.assertLessEqual(y+height,lane.height()+.1,(target.objectName(),y,height,lane.height(),lane.property('contentY')))
            self.assertGreaterEqual(lane.property('contentY'),0)
            self.assertLessEqual(lane.property('contentY'),max(0,lane.property('contentHeight')-lane.height())+.1)
        tab_to(last)
        self.assertGreater(lane.property('contentY'),0)
        QTest.keyClick(self.window,Qt.Key_Space);self.pump();self.assertEqual(actions.property('accountId'),target_account)
        tab_to(asset)
        QTest.keyClick(self.window,Qt.Key_Enter);self.pump()
        self.assertEqual((actions.property('accountId'),actions.property('assetId')),(target_account,'owned-asset-two'))
        tab_to(first,Qt.Key_Backtab)
        self.assertEqual(self.host.calls,[])

    def test_panels_use_both_saved_tokens_and_readable_existing_text_symbols(self):
        # These are both current saved dark palettes, not a claimed light theme.
        for theme in THEMES:
            self.theme(theme)
            self.assertEqual(self.window.property('canvas').name(),TOKENS['canvas'])
            self.assertEqual(self.window.property('surface').name(),TOKENS['surface'])
            self.assertEqual(self.window.property('cyan').name(),TOKENS['accent'])
            self.assertEqual(self.window.property('frameBorder').name(),TOKENS['frameBorder'])
            roles=json.loads(self.window.property('rolesJson'))
            for mode in ('FLOW','COMMAND','WALLET'):
                self.mode(mode)
                host=self.item(dict(FLOW='flow',COMMAND='commands',WALLET='wallet')[mode])
                self.assertFalse(self.window.grabWindow().isNull())
                for item in self.items(host):
                    text=item.property('text');color=item.property('color')
                    if not text or not hasattr(color,'name') or not item.isVisible():continue
                    if color.name() in (roles['text'],roles['muted'],roles['dim'],roles['accent']):
                        self.assertGreaterEqual(contrast(color.name(),roles['panel']),4.5,(mode,text))
            self.assertFalse(self.host.calls,'Render/theme selection must not dispatch actions')


if __name__=='__main__':unittest.main()
