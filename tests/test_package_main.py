"""Actual Main functions, actual Qt palette and asynchronous mock host signals."""
from contextlib import ExitStack
import json,os,re
from pathlib import Path
import unittest
from unittest.mock import patch
import tests.test_command_palette as palette_contract

PROJECT=next(p for p in Path(__file__).resolve().parents if (p/'backend').is_dir())
SOURCE=Path(os.environ.get('GG_PACKAGE_MAIN_SOURCE',PROJECT/'qml/Main.qml'))
PALETTE=Path(os.environ.get('GG_PACKAGE_MAIN_PALETTE',PROJECT/'qml/components/CommandPalette.qml'))
NEW_FUNCTIONS=('packagePlain','packageRef','packageRefMatches','packageRows','currentPackage',
 'currentPackagePreflight','invalidateWorkbenchPackages','packagePendingReceipt','refreshWorkbenchPackages',
 'acceptWorkbenchPackages','requestPackagePreflight','requestPackageBaseline','acceptWorkbenchPackageResult',
 'packageCommandLabel','packageCommandOrigin','packageCommandRows')
METRICS={}


def package(index=1,name='Owned package'):
    return dict(id='package-'+format(index,'024x'),source_revision=format(index,'064x'),name=name,
        version={'declared':'1.0','status':'DECLARED','loaded':None},provider='Owned provider',task='Owned task',
        supported_engines=['GPTUI'],root='owned/source/'+str(index),format='SKILL',artifact_kind='INSTRUCTION_PACKAGE',
        content_kind='SKILL',management='LOCAL_EDITABLE',origins=[],executed=False,action_authority='NONE',
        stages={'installation':{'status':'UNKNOWN'},'loading':{'status':'UNKNOWN'},'integration':{'status':'UNKNOWN'},
                'discovery':{'status':'CATALOG_DETECTED','engine_verified':False}})


def reference(row):return {key:row[key] for key in ('id','source_revision')}


def baseline(index=1,row=None):
    row=row or package()
    return dict(id=format(index,'064x'),schema='gg.workbench.package-baseline.v1',name=row['name'],
        reference=reference(row),created_at='2026-11-30T12:00:0'+str(index)+'Z',coverage='COMPLETE_STATIC',
        declaration={'version':row['version'],'provider':row['provider'],'task':row['task'],
                     'supported_engines':row['supported_engines'],'origins':[{'value':row['root']}]})


class PackageMainTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.Harness=type('OwnedPackagePaletteHarness',(palette_contract.CommandPaletteTests,),{})
        cls.Harness.setUpClass();cls.addClassCleanup(cls.Harness.doClassCleanups)

    def setUp(self):
        self.resources=ExitStack();self.addCleanup(self.resources.close)
        main=SOURCE.read_text(encoding='utf-8');original_read=palette_contract.read_qml
        original_function=palette_contract.main_function
        # Only the keyboard measurement observes pure JSON reads through an
        # equivalent parser wrapper; QV4 may inline the global JSON.parse.
        tracking=self._testMethodName=='test_actual_keyboard_with_upper_metadata_stays_in_ram'
        functions='\n'.join(original_function(main,name).replace('JSON.parse(', 'root.metadataParse(')
                            if tracking else original_function(main,name) for name in NEW_FUNCTIONS)
        declarations=[]
        for name in ('packagesJson','packageResultJson','packageBaselines','packageSelection','packageOperation',
                     'packageRefreshPending','packageContextEpoch','packageRefreshSelection'):
            declaration=re.search(r'(?m)^    property [^\n]*\b'+name+r':[^\n]*$',main)
            self.assertIsNotNone(declaration,name);declarations.append(declaration.group())
        for name in ('packageCatalogData','packagePreflightData'):
            declaration=re.search(r'(?m)^    property [^\n]*\b'+name+r':[^\n]*$',main)
            if declaration:declarations.append(declaration.group())
        for name in ('packagesRefreshRequested','packagePreflightRequested'):
            declarations.append(re.search(r'(?m)^    signal '+name+r'\([^\n]*$',main).group())
        handlers='\n'.join(re.search(r'(?m)^    '+name+r':[^\n]*$',main).group() for name in
            ('onPackagesRefreshRequested','onPackagePreflightRequested','onEngineTargetChanged','onActiveChatSessionChanged'))
        connections='\n'.join(re.search(r'(?m)^        function '+name+r'\([^\n]*$',main).group() for name in
            ('onWorkbenchPackagesChanged','onWorkbenchPackageResultChanged'))
        peer='''
    property string activeChatSession:'owned-session'
    property var packageCalls:[]
    property string pendingSeen:''
    property int packageIo:0
    property var metadataReadCounts:({calls:0})
    property var savedJsonParse:null
    function metadataParse(raw) {
        if(String(raw).length>2 && (raw===root.packagesJson || raw===root.packageResultJson))
            root.metadataReadCounts.calls+=1
        return JSON.parse(raw)
    }
    QtObject {
        id:packageHost
        property int generation:0
        signal workbenchPackagesChanged(string payload)
        signal workbenchPackageResultChanged(string payload)
        function pending(kind,reference) {
            generation+=1
            return JSON.stringify({schema:'gg.workbench.package-request.v1',state:'PENDING',
                generation:generation,operation:kind,reference:reference})
        }
        function toolAdapterCatalog(){return JSON.stringify({schema:'gg.workbench.tool-catalog-request.v1',state:'PENDING',generation:1})}
        function loadWorkbenchPackages(){root.packageIo+=1;root.packageCalls=root.packageCalls.concat([{kind:'list'}]);return pending('list',null)}
        function preflightWorkbenchPackage(raw){
            root.pendingSeen=JSON.parse(root.packageResultJson).uiState || ''
            var ref=JSON.parse(raw);root.packageIo+=1
            root.packageCalls=root.packageCalls.concat([{kind:'preflight',reference:ref}]);return pending('preflight',ref)
        }
        function snapshotWorkbenchPackage(raw){var ref=JSON.parse(raw);root.packageIo+=1;root.packageCalls=root.packageCalls.concat([{kind:'snapshot',reference:ref}]);return pending('snapshot',ref)}
        function compareWorkbenchPackage(saved,raw){var ref=JSON.parse(raw);root.packageIo+=1;root.packageCalls=root.packageCalls.concat([{kind:'compare',baseline:saved,reference:ref}]);return pending('compare',ref)}
    }
    Component.onCompleted:root.surfaceHost=packageHost
    Connections {target:packageHost
CONNECTIONS
    }
'''.replace('CONNECTIONS',connections)
        # These older catalog tests intentionally omit the transfer controller.
        # The actual transfer controller/Main/host chain has its own Qt tests.
        for name, result in (('packageTransferRows', '[]'), ('packageTransferNotice', '""')):
            if not re.search(r'\bfunction\s+'+name+r'\s*\(', functions):
                peer+='\n    function '+name+'(){return '+result+'}\n'
        extra='\n'+'\n'.join(declarations)+'\n'+handlers+'\n'+peer+'\n'+functions
        def reading(path):
            if path==PROJECT/'qml/Main.qml':return main
            if path==PROJECT/'qml/components/CommandPalette.qml':return PALETTE.read_text(encoding='utf-8')
            return original_read(path)
        def extracting(source,name):
            result=original_function(source,name)
            return result+extra if source==main and name=='refreshToolAdapterCatalog' else result
        self.resources.enter_context(patch.object(palette_contract,'read_qml',side_effect=reading))
        self.resources.enter_context(patch.object(palette_contract,'main_function',side_effect=extracting))
        self.h=self.Harness('test_swedish_synonyms_accents_and_word_order_do_not_execute')
        self.h.setUp();self.addCleanup(self.h.tearDown)

    def js(self,expression):return self.h.js(expression)
    def read(self,expression):return json.loads(self.js('JSON.stringify('+expression+')'))
    def invoke(self,function,*args):return self.js(function+'('+','.join(json.dumps(a) for a in args)+')')
    def emit(self,signal,data):
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0,lambda:self.js('surfaceHost.'+signal+'('+json.dumps(json.dumps(data))+')'))
        self.h.wait()
    def catalog(self,rows=None,baselines=None):
        rows=rows or [package()]
        self.js('packagesRefreshRequested()')
        data={'schema':'gg.workbench.package-catalog.v1','executed':False,'action_authority':'NONE',
              'context':{'engine':'GPTUI','runtime_verified':False},'packages':rows,'baselines':baselines or [],'omissions':[]}
        self.emit('workbenchPackagesChanged',data)
        return data
    def preflight(self,row=None):
        row=row or package();ref=reference(row)
        self.invoke('requestPackagePreflight',json.dumps(ref))
        data={'schema':'gg.workbench.package-preflight.v1','result_kind':'preflight','reference':ref,
              'package_id':ref['id'],'source_revision':ref['source_revision'],'authority':'NONE','executed':False,
              'behavior_verified':False,'integration':'UNKNOWN','status':'STATIC_REVIEW','resources':[],'content_refs':[]}
        self.emit('workbenchPackageResultChanged',data)
        return data

    def test_no_package_io_at_startup_command_open_or_quickopen(self):
        self.assertEqual(self.js('packageIo'),0)
        self.js('openCommandPalette()');self.js('openQuickOpen()')
        self.assertEqual(self.js('packageIo'),0)
        self.assertFalse(any(row.get('packageAction') for row in self.read('quickOpenRows()')))

    def test_explicit_catalog_refresh_preserves_query_and_selected_command(self):
        self.js('commandPalette.query="inställningar";commandPalette.selectCommandId("settings.PROFILES")')
        selected=self.js('commandPalette.selectedCommandId()');self.catalog()
        self.assertEqual(self.js('commandPalette.query'),'inställningar')
        self.assertEqual(self.js('commandPalette.selectedCommandId()'),selected)
        self.assertEqual(len(self.read('packageRows()')),1)
        self.assertIn('inte verifierade',self.js('commandPalette.statusMessage'))

    def test_same_ref_reinspection_is_pending_before_host_call(self):
        self.catalog();self.preflight()
        self.assertIsNotNone(self.read('currentPackagePreflight()'))
        self.invoke('requestPackagePreflight',json.dumps(reference(package())))
        self.assertEqual(self.js('pendingSeen'),'PENDING')
        self.assertEqual(self.read('JSON.parse(packageResultJson)')['uiState'],'PENDING')
        self.assertIsNone(self.read('currentPackagePreflight()'))

    def test_wrong_ref_scope_or_ready_claims_never_publish_preflight(self):
        self.catalog();row=package();self.invoke('requestPackagePreflight',json.dumps(reference(row)))
        valid={'schema':'gg.workbench.package-preflight.v1','result_kind':'preflight','reference':reference(row),
               'package_id':row['id'],'source_revision':row['source_revision'],'authority':'NONE','executed':False,
               'behavior_verified':False,'integration':'UNKNOWN','status':'STATIC_REVIEW'}
        for change in ({'reference':reference(package(2))},{'executed':True},{'authority':'TASK_SCOPED'},
                       {'integration':'READY'},{'package_id':package(2)['id']},{'schema':'wrong'}):
            self.emit('workbenchPackageResultChanged',{**valid,**change})
            self.assertIsNone(self.read('currentPackagePreflight()'))
        self.emit('workbenchPackageResultChanged',valid)
        self.assertIsNotNone(self.read('currentPackagePreflight()'))

    def test_declared_policy_blocked_integration_remains_readable_without_readiness(self):
        row=package();row['stages']['integration']['status']='POLICY_BLOCKED'
        self.catalog([row]);self.assertEqual(len(self.read('packageRows()')),1)
        self.invoke('requestPackagePreflight',json.dumps(reference(row)))
        data={'schema':'gg.workbench.package-preflight.v1','result_kind':'preflight','reference':reference(row),
              'package_id':row['id'],'source_revision':row['source_revision'],'authority':'NONE','executed':False,
              'behavior_verified':False,'integration':'POLICY_BLOCKED','status':'STATIC_REVIEW'}
        self.emit('workbenchPackageResultChanged',data)
        result=self.read('currentPackagePreflight()')
        self.assertIsNotNone(result);self.assertEqual(result['integration'],'POLICY_BLOCKED')
        self.assertEqual(result['authority'],'NONE');self.assertFalse(result['executed'])
        self.assertEqual(self.read('packageOperation'),{})

    def test_stale_or_error_result_has_no_false_done(self):
        self.catalog();ref=reference(package());self.invoke('requestPackagePreflight',json.dumps(ref))
        self.emit('workbenchPackageResultChanged',{'result_kind':'preflight','reference':ref,'error':'PACKAGE_SOURCE_CHANGED'})
        self.assertEqual(self.read('JSON.parse(packageResultJson)')['uiState'],'STALE')
        self.assertIsNone(self.read('currentPackagePreflight()'))
        self.assertIn('ändrats',self.js('commandPalette.statusMessage'))

    def test_engine_session_and_refresh_invalidate_cached_inspection_without_extra_io(self):
        for expression in ('engineTarget="GROK_TUI"','activeChatSession="new-session"'):
            self.js('engineTarget="GPT_TUI";activeChatSession="owned-session"')
            self.catalog();self.preflight();count=self.js('packageIo')
            self.js(expression)
            self.assertEqual(self.js('packageIo'),count)
            self.assertEqual(self.read('packageRows()'),[])
            self.assertEqual(self.read('packageSelection'),{})
            self.assertEqual(self.read('JSON.parse(packageResultJson)'),{})
        self.js('engineTarget="GPT_TUI"');self.catalog();self.preflight()
        self.js('refreshWorkbenchPackages()')
        self.assertEqual(self.read('packageRows()'),[])
        self.assertEqual(self.read('JSON.parse(packageResultJson)'),{})

    def test_catalog_scope_and_false_loaded_fields_are_rejected(self):
        self.js('refreshWorkbenchPackages()')
        row=package();row['stages']['loading']['status']='READY'
        self.emit('workbenchPackagesChanged',{'schema':'gg.workbench.package-catalog.v1','executed':False,
            'action_authority':'NONE','context':{'engine':'GPTUI','runtime_verified':False},'packages':[row],'baselines':[]})
        self.assertEqual(self.read('packageRows()'),[])
        self.assertIn('okänd status',self.js('commandPalette.statusMessage'))

    def test_explicit_snapshot_waits_for_real_ack_and_never_replaces_preflight(self):
        row=package();self.catalog();preflight=self.preflight();saved=baseline(row=row)
        self.js('executeCommand("package.snapshot")')
        self.assertEqual(self.read('packageBaselines'),[])
        self.assertIn('Sparar',self.js('commandPalette.statusMessage'))
        self.assertEqual(self.read('JSON.parse(packageResultJson)'),preflight)
        self.emit('workbenchPackageResultChanged',{'schema':'gg.workbench.package-baseline-snapshot.v1',
            'result_kind':'snapshot','reference':reference(row),'status':'BASELINE_RECORDED',
            'baseline_id':saved['id'],'baseline':{k:v for k,v in saved.items() if k!='id'},
            'runtime_verified':False,'action_authority':'NONE'})
        self.assertEqual(len(self.read('packageBaselines')),1)
        self.assertIn('Baseline sparad',self.js('commandPalette.statusMessage'))
        self.assertEqual(self.read('JSON.parse(packageResultJson)'),preflight)

    def test_compare_uses_explicit_baseline_id_not_matching_package_name(self):
        one=baseline(1);two=baseline(2)
        self.catalog(baselines=[one,two]);preflight=self.preflight()
        self.invoke('executeCommand','package.compare.'+two['id'])
        last=self.read('packageCalls')[-1]
        self.assertEqual(last['kind'],'compare');self.assertEqual(last['baseline'],two['id'])
        self.assertEqual(self.read('JSON.parse(packageResultJson)'),preflight)
        self.emit('workbenchPackageResultChanged',{'schema':'gg.workbench.package-baseline-compare.v1',
            'result_kind':'compare','reference':reference(package()),'baseline_id':one['id'],'status':'UNCHANGED',
            'runtime_verified':False,'action_authority':'NONE'})
        self.assertIn('väntar',self.js('commandPalette.statusMessage'))
        self.emit('workbenchPackageResultChanged',{'schema':'gg.workbench.package-baseline-compare.v1',
            'result_kind':'compare','reference':reference(package()),'baseline_id':two['id'],'status':'INCOMPLETE',
            'runtime_verified':False,'action_authority':'NONE'})
        self.assertIn('luckor',self.js('commandPalette.statusMessage'))
        self.assertNotIn('klar',self.js('commandPalette.statusMessage'))

    def test_metadata_is_bounded_plaintext_and_actual_unicode_controls_are_removed(self):
        name='<b>Own</b>\x9b\u202e\u2067\ufeff package'
        self.catalog(rows=[package(name=name)],baselines=[baseline()])
        safe=self.invoke('packagePlain',name,200)
        for char in ('\x9b','\u202e','\u2067','\ufeff'):self.assertNotIn(char,safe)
        self.assertIn('<b>Own</b>',safe)
        rows=self.read('packageCommandRows()')
        visible=' '.join(str(r.get(k,'')) for r in rows for k in ('label','description','parameters','example'))
        self.assertNotIn(package()['id'],visible);self.assertNotIn(package()['source_revision'],visible)
        self.assertNotIn(baseline()['id'],visible)
        self.h.query('Own');self.h.wait()
        items=[];stack=[self.h.palette];seen=set()
        while stack:
            item=stack.pop()
            if id(item) in seen:continue
            seen.add(id(item));items.append(item)
            stack.extend(item.childItems())
        labels=[item for item in items
                if isinstance(item.property('text'),str) and '<b>Own</b>' in item.property('text')]
        self.assertTrue(labels,'The actual metadata label was not instantiated')
        for item in labels:
            self.assertTrue(self.h.js('textFormat === Text.PlainText',item))
        for expression in ('String(modelData.label || modelData.id || "COMMAND")',
                           'String(modelData.keybinding || modelData.category || "")',
                           'String(modelData.description || "")'):
            self.assertIn('text: '+expression+'\n                            textFormat: Text.PlainText',PALETTE.read_text())
        self.assertLess(len(self.invoke('packagePlain','x'*5000,100)),101)
        METRICS['unicode_controls_checked']=4

    def test_builtin_dispatch_query_remains_unchanged(self):
        self.catalog();self.preflight();self.js('commandPalette.query="inställningar"')
        self.js('executeCommand("settings.PROFILES")')
        self.assertTrue(self.js('settingsOpen'))
        self.assertEqual(self.js('settingsPopup.page'),'PROFILES')

    def test_ui_root_ref_injection_and_unregistered_command_have_no_host_effect(self):
        self.catalog();before=self.js('packageIo');ref=reference(package())
        self.invoke('requestPackagePreflight',json.dumps({**ref,'root':'private/path'}))
        self.assertEqual(self.js('packageIo'),before)
        self.assertFalse(self.invoke('executeCommand','package.compare.'+'f'*64))
        self.assertEqual(self.js('packageIo'),before)

    def test_actual_keyboard_with_upper_metadata_stays_in_ram(self):
        from PySide6.QtCore import Qt
        from PySide6.QtQuick import QQuickItem
        from PySide6.QtTest import QTest
        import time
        rows=[package(index+1,'Owned '+str(index+1)) for index in range(64)]
        saved=[]
        for index in range(32):
            item=baseline(index+1)
            item['created_at']='2026-11-30T12:'+format(index,'02')+':00Z'
            item['content_refs']=[{'path':'owned/source/file-'+str(n)+'.txt','status':'PRESENT',
                'source_sha256':format(n+1,'064x'),'bytes':1024} for n in range(30)]
            saved.append(item)
        baseline_bytes=len(json.dumps(saved).encode('utf-8'))
        self.assertLessEqual(baseline_bytes,256*1024)
        self.catalog(rows,saved);self.preflight(rows[0])
        self.js('metadataReadCounts.calls=0;metadataParse(packagesJson)')
        self.assertEqual(self.js('metadataReadCounts.calls'),1,'The parse counter itself was not observed')
        self.js('metadataReadCounts.calls=0')
        before=self.js('packageIo');started=time.perf_counter()
        try:
            field=self.h.palette.findChild(QQuickItem,'commandPaletteField')
            field.setProperty('text','');field.forceActiveFocus();self.h.app.processEvents()
            for character in 'baseline':
                QTest.keyClick(self.h.window,Qt.Key(ord(character.upper())))
                self.h.app.processEvents()
                self.js('commandPaletteRows()')
            elapsed=round((time.perf_counter()-started)*1000,3)
            self.assertEqual(field.property('text'),'baseline')
            self.assertEqual(self.js('metadataReadCounts.calls'),0)
            self.assertEqual(self.js('packageIo'),before)
            METRICS.update(keyboard_characters=8,keyboard_elapsed_ms=elapsed,
                catalog_rows=64,baseline_rows=32,baseline_json_bytes=baseline_bytes,
                metadata_json_parses_on_query=self.js('metadataReadCounts.calls'))
        finally:self.js('metadataReadCounts.calls=0')


    def test_explicit_refresh_preserves_selected_package_and_baseline_ids(self):
        rows=[package(1),package(2)];saved=[baseline(1),baseline(2)]
        cases=[('Förkontrollera','package.inspect.'+rows[1]['id']),
               ('Jämför','package.compare.'+saved[1]['id'])]
        for query,chosen in cases:
            with self.subTest(command=chosen):
                data=self.catalog(rows,saved)
                self.h.query(query);self.h.wait()
                self.assertTrue(self.js('commandPalette.selectCommandId('+json.dumps(chosen)+')'))
                self.assertEqual(self.js('commandPalette.selectedCommandId()'),chosen)
                self.assertTrue(self.invoke('refreshWorkbenchPackages'))
                self.h.wait()
                self.assertEqual(self.read('packageRows()'),[])
                self.assertEqual(self.read('packageSelection'),{})
                self.emit('workbenchPackagesChanged',data)
                self.assertEqual(self.js('commandPalette.query'),query)
                self.assertEqual(self.js('commandPalette.selectedCommandId()'),chosen)

    def test_refresh_selection_is_ram_only_and_cleared_on_context_change(self):
        rows=[package(1),package(2)];chosen='package.inspect.'+rows[1]['id']
        for change in ('engineTarget="GROK_TUI"','activeChatSession="new-session"'):
            with self.subTest(change=change):
                self.js('engineTarget="GPT_TUI";activeChatSession="owned-session"')
                data=self.catalog(rows)
                self.h.query('Förkontrollera');self.h.wait()
                self.assertTrue(self.js('commandPalette.selectCommandId('+json.dumps(chosen)+')'))
                self.assertTrue(self.invoke('refreshWorkbenchPackages'))
                self.assertEqual(self.js('packageRefreshSelection'),chosen)
                calls=self.js('packageIo');self.js(change)
                self.assertEqual(self.js('packageRefreshSelection'),'')
                self.assertEqual(self.js('packageIo'),calls)
                self.assertFalse(self.js('packageRefreshPending'))
                self.emit('workbenchPackagesChanged',data)
                self.assertEqual(self.read('packageRows()'),[])

if __name__=='__main__':unittest.main()
