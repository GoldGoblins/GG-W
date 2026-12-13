"""Whole12.49: actual local originals, durable review, normal CLI and Qt."""
from __future__ import annotations
from contextlib import closing
import json,os,sqlite3,sys,time,unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
os.environ.setdefault('QT_QUICK_BACKEND','software')
os.environ.setdefault('QT_QUICK_CONTROLS_STYLE','Basic')
from PySide6.QtCore import QCoreApplication,QEvent,QObject,QPointF,QUrl,Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from shiboken6 import delete
from backend import data_vault as vault,data_vault_context as ctx,data_vault_lint as lint,research_desk as desk
from backend.platform_process import run_bounded
from backend.test_artifact_budget import ArtifactBudget
from tests.test_data_vault_context import Host,variant,find
PROJECT=Path(__file__).resolve().parents[1]


class VaultLintTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([]);cls.app.setQuitOnLastWindowClosed(False)
        QFontDatabase.addApplicationFont('C:/Windows/Fonts/arial.ttf')
    def setUp(self):
        self.outer=TemporaryDirectory(prefix='gg-vault-lint-');self.budget=ArtifactBudget(Path(self.outer.name));self.budget.__enter__()
        self.base=self.budget.path;self.notes=self.base/'notes';self.notes.mkdir();self.mounts=[str(self.notes)]
        self.entries=vault.roots(self.mounts);self.branch=next(k for k,v in self.entries.items() if v[1]==self.notes)
        self.patcher=patch.object(desk,'ROOT',self.base/'private');self.patcher.start()
        self.project=desk.create_project('Lint source')['project_id']
        self.context=ctx.command(self.entries,'create',dict(project_id=self.project,title='Chosen notes',branch=self.branch,folder=''))
        self.config=dict(allowed_tags=['approved','project/demo'],mocs=['MOC.md'],planned_links=[{'from':'A.md','target':'Next'}])
        self.shared='This exact shared paragraph is a literal overlap observation and never proof that two documents mean the same thing.'
        self.write('A.md','---\ntags: ["approved"]\n---\n# A\n#unexpected #project/demo\n[[Next]] [[Gone]]\n\n'+self.shared+'\n')
        self.write('B.md','# B\n\n'+self.shared+'\n')
        self.write('Duplicate.md',(self.notes/'B.md').read_text(encoding='utf-8'))
        self.write('MOC.md','# Index\n[[A]]\n[[B]]\n')
    def tearDown(self):
        try:self.patcher.stop();self.budget.check_budget()
        finally:
            try:self.budget.__exit__(*sys.exc_info())
            finally:self.outer.cleanup()
    def write(self,path,body):
        target=self.notes/path;target.parent.mkdir(parents=True,exist_ok=True);target.write_text(body,encoding='utf-8')
    def call(self,op,**kwargs):return ctx.command(self.entries,op,dict(context_id=self.context['context_id'],**kwargs))
    def scan(self):return self.call('lint',expected_head=self.context['head'],config=self.config)
    def test_taxonomy_moc_planned_broken_duplicate_overlap_and_originals_unchanged(self):
        before={p.name:p.read_bytes() for p in self.notes.glob('*.md')};report=self.scan()
        self.assertEqual(report['coverage'],'COMPLETE_WITHIN_SELECTED_FOLDER',report)
        kinds={r['kind'] for r in report['findings']}
        self.assertTrue({'TAG_OUTSIDE_TAXONOMY','PLANNED_FORWARD_LINK','LINK_MISSING','MERGE_CANDIDATE_EXACT','MERGE_CANDIDATE_OVERLAP','MOC_NOT_LINKED'}<=kinds)
        self.assertFalse(any(f['kind']=='MOC_NOT_LINKED' and f['path'] in {'A.md','B.md'} for f in report['findings']))
        self.assertEqual(before,{p.name:p.read_bytes() for p in self.notes.glob('*.md')})
        self.assertEqual((report['source_writes'],report['action_authority'],report['model_calls']),(0,'NONE',0))
    def test_review_history_keeps_old_proposals_versions_and_decisions_after_source_change(self):
        report=self.scan();issue=next(f for f in report['findings'] if f['kind']=='MERGE_CANDIDATE_EXACT')
        accepted=self.call('lint-review',report_id=report['id'],issue_id=issue['id'],state='ACCEPTED_PROPOSAL',note='Inspect both originals before editing')
        self.assertEqual(accepted['source_state'],'CURRENT');self.assertEqual(accepted['review_decisions'][-1]['state'],'ACCEPTED_PROPOSAL')
        self.write(issue['path'],'Changed retained original\n')
        again=self.call('lint-history',report_id=report['id'])
        self.assertEqual(again['findings'],report['findings']);self.assertEqual(again['source_state'],'NEEDS_REVIEW')
        opened=self.call('lint-open',report_id=report['id'],path=issue['path'])
        self.assertEqual((opened['source_state'],opened['document']['text']),('CHANGED','Changed retained original\n'))
        rejected=self.call('lint-review',report_id=report['id'],issue_id=issue['id'],state='REJECTED',note='Keep separate')
        self.assertEqual([d['state'] for d in rejected['review_decisions']],['ACCEPTED_PROPOSAL','REJECTED'])
        with self.assertRaisesRegex(ValueError,'SOURCE_NOT_OBSERVED'):self.call('lint-open',report_id=report['id'],path='../other.md')
    def test_code_and_external_links_are_excluded_assets_exist_and_planned_resolved_is_not_pending(self):
        self.write('A.md','# A\n```md\n#false [[NotReal]]\n```\n`#inline [[AlsoFake]]`\nhttps://example.invalid\n![asset](plot.png)\n[[Next]]\n')
        (self.notes/'plot.png').write_bytes(b'Not read as an image by lint')
        self.write('Next.md','# Next\n')
        report=self.scan();findings=[f for f in report['findings'] if f['path']=='A.md']
        self.assertFalse(any(f.get('target') in {'NotReal','AlsoFake','plot.png','Next'} for f in findings),findings)
        self.assertFalse(any(f.get('tag') in {'false','inline'} for f in findings))
    def test_ambiguous_names_removed_anchor_and_unknown_tag_syntax_are_not_guessed(self):
        self.write('L/Same.md','# Left\n');self.write('R/Same.md','# Right\n')
        self.write('A.md','---\ntags: [unquoted, YAML]\n---\n[[Same]] [[B#Removed]]\n')
        report=self.scan();kinds={f['kind'] for f in report['findings'] if f['path']=='A.md'}
        self.assertTrue({'LINK_AMBIGUOUS','LINK_ANCHOR_UNRESOLVED','TAG_SYNTAX_UNKNOWN'}<=kinds)
    def test_limits_are_partial_missing_outside_inventory_stays_unresolved(self):
        with patch.object(lint,'MAX_NOTES',2):report=self.scan()
        self.assertEqual(report['coverage'],'PARTIAL');self.assertIn('NOTE_OR_TIME_LIMIT',report['gaps'])
        self.assertFalse(any(f['kind'] in {'LINK_MISSING','MOC_NOT_LINKED'} for f in report['findings']))
        with patch.object(lint,'MAX_FINDINGS',1):report=self.scan()
        self.assertEqual(report['coverage'],'PARTIAL');self.assertIn('FINDING_LIMIT',report['gaps'])
    def test_stale_context_forged_config_foreign_report_and_missing_mount_are_refused(self):
        for config in ({},dict(self.config,allowed_tags=[{}]),dict(self.config,extra='authority')):
            with self.assertRaises(ValueError):self.call('lint',expected_head=self.context['head'],config=config)
        with self.assertRaisesRegex(ValueError,'HEAD_CHANGED'):self.call('lint',expected_head='old',config=self.config)
        report=self.scan();other=ctx.command(self.entries,'create',dict(project_id=desk.create_project('Other')['project_id'],title='Other project',branch=self.branch,folder=''))
        with self.assertRaisesRegex(ValueError,'REPORT_NOT_FOUND'):ctx.command(self.entries,'lint-history',dict(context_id=other['context_id'],report_id=report['id']))
        missing=ctx.command(vault.roots([]),'lint-history',dict(context_id=self.context['context_id'],report_id=report['id']))
        self.assertEqual(missing['source_state'],'NEEDS_REVIEW')
    def test_public_cli_reopens_saved_queue_without_rescanning_or_changing_sources(self):
        report=self.scan();request=self.base/'request.json';request.write_text(json.dumps(dict(folders=self.mounts,op='lint-history',payload=dict(context_id=self.context['context_id'],report_id=report['id']))),encoding='utf-8')
        # run_bounded inherits the explicit local store, not Main's state.
        with patch.dict(os.environ,{'GG_RESEARCH_DESK_ROOT':str(desk.ROOT)}):
            code,out,err,trigger=run_bounded([sys.executable,'-X','utf8','-B',str(PROJECT/'gg-knowledge'),'vault',str(request)],cwd=PROJECT,timeout=12,max_output_bytes=65536)
        self.assertEqual((code,trigger),(0,'NONE'),err);saved=json.loads(out)
        self.assertEqual(saved['findings'],report['findings']);self.assertEqual(saved['source_state'],'CURRENT')
    def test_context_race_is_rejected_atomically_before_new_report(self):
        original=lint.scan
        def mutate(*args,**kwargs):
            report=original(*args,**kwargs)
            # A second real connection bypasses Research's intentional same-
            # thread transaction reuse and commits an actual competing head.
            with closing(sqlite3.connect(str(desk.ROOT/desk.DB_NAME))) as db:
                db.row_factory=sqlite3.Row
                record=ctx.load(db,self.context['context_id']);body=dict(record['body'],title='New selection revision')
                ctx.append(db,body,record['id'])
                db.commit()
            return report
        with patch.object(lint,'scan',side_effect=mutate):
            with self.assertRaisesRegex(ValueError,'HEAD_CHANGED'):self.scan()
        self.assertEqual(self.call('lint-history')['reports'],[])
    def test_missing_replaced_root_and_storage_failure_do_not_open_unobserved_file(self):
        report=self.scan();self.notes.rename(self.base/'old-notes');self.notes.mkdir();self.write('A.md','Unrelated replacement')
        reopened=self.call('lint-history',report_id=report['id']);self.assertEqual(reopened['source_state'],'NEEDS_REVIEW')
        with self.assertRaisesRegex(ValueError,'FOLDER_CHANGED'):self.call('lint-open',report_id=report['id'],path='A.md')
        with patch.object(lint,'_tables',side_effect=sqlite3.OperationalError('Owned failure')):
            failed=self.call('lint-history')
        self.assertEqual((failed['reason'],failed['source_writes']),('VAULT_LINT_STORAGE_UNCERTAIN',0))
    def test_reused_path_opens_only_proven_moved_original_or_refuses_and_rechecks_after_read(self):
        report=self.scan();old=(self.notes/'A.md').read_text(encoding='utf-8');(self.notes/'A.md').rename(self.notes/'Moved-A.md')
        self.write('A.md','Unrelated replacement file')
        opened=self.call('lint-open',report_id=report['id'],path='A.md')
        self.assertEqual(opened['document']['text'],old);self.assertEqual(opened['path'],'Moved-A.md');self.assertTrue(opened['moved'])
        original=ctx.read_stable
        def replacing(entries,key,path):
            if path=='Moved-A.md':
                replacement=self.notes/'replacement.md';replacement.write_text('Different file after lookup',encoding='utf-8');replacement.replace(self.notes/path)
            return original(entries,key,path)
        with patch.object(ctx,'read_stable',side_effect=replacing):
            with self.assertRaisesRegex(ValueError,'IDENTITY_CHANGED'):self.call('lint-open',report_id=report['id'],path='A.md')
        with self.assertRaisesRegex(ValueError,'MISSING_OR_UNKNOWN|IDENTITY_UNKNOWN'):self.call('lint-open',report_id=report['id'],path='A.md')
    def test_link_precedence_matches_existing_resolver_and_fragments_are_not_tags(self):
        self.write('sub/A.md','[local](B.md)\n[Jump](#Detail)\n# Detail\n[[B#Detail]]\n')
        self.write('sub/B.md','# Detail\nLocal note\n');self.write('B.md','# Detail\nRoot note\n')
        report=self.scan();findings=[f for f in report['findings'] if f['path']=='sub/A.md']
        self.assertFalse(any(f['kind'].startswith('LINK_') or f.get('tag')=='Detail' for f in findings),findings)
        self.assertEqual(vault.follow_link(self.entries,self.branch,'sub/A.md','B.md',False),'sub/B.md')
    def test_delimiter_length_and_multiline_inline_code_do_not_leak_tags_or_links(self):
        self.write('A.md','# A\n`` literal ` inside #false [[Ghost]] ``\n\n``multiline\n#alsoFalse [[Ghost2]]\n``\n#approved\n')
        report=self.scan();findings=[f for f in report['findings'] if f['path']=='A.md']
        self.assertFalse(any(f.get('tag') in {'false','alsoFalse'} or f.get('target') in {'Ghost','Ghost2'} for f in findings),findings)
        self.assertEqual(next(s for s in report['sources'] if s['path']=='A.md')['tags'],['approved'])
    def test_empty_report_still_binds_original_root(self):
        for path in self.notes.glob('*.md'):path.unlink()
        self.config=dict(allowed_tags=[],mocs=[],planned_links=[]);report=self.scan();self.assertEqual(report['sources'],[])
        current=self.call('lint-history',report_id=report['id']);self.assertEqual(current['root_state'],'CURRENT')
        self.notes.rename(self.base/'old-empty-root');self.notes.mkdir()
        changed=self.call('lint-history',report_id=report['id']);self.assertEqual((changed['root_state'],changed['source_state']),('UNKNOWN','NEEDS_REVIEW'))
    def test_actual_qt_scan_accept_source_and_history_buttons(self):
        host=Host(self.mounts);view=QQuickView()
        def wait(predicate):
            end=time.monotonic()+6
            while time.monotonic()<end:
                self.app.processEvents()
                if predicate():return
                QTest.qWait(5)
            self.fail('LINT_QT_DEADLINE')
        def item(name):
            node=view.findChild(QObject,name) or find(view.contentItem(),name)
            self.assertIsNotNone(node,name);return node
        def click(name):
            node=item(name);self.assertTrue(node.isEnabled());point=node.mapToScene(QPointF(node.width()/2,node.height()/2)).toPoint()
            QTest.mouseClick(view,Qt.LeftButton,Qt.NoModifier,point);self.app.processEvents()
        try:
            view.setResizeMode(QQuickView.SizeRootObjectToView);view.setInitialProperties({'host':host})
            view.setSource(QUrl.fromLocalFile(str(PROJECT/'qml/components/DataVault.qml')))
            self.assertEqual(view.status(),QQuickView.Ready,[e.toString() for e in view.errors()]);view.resize(1000,800)
            root=view.rootObject();root.setProperty('host',host);root.setProperty('projectContext',self.context);view.show();self.app.processEvents();root.openVaultLint()
            item('dataVaultLintTags').setProperty('text','approved,project/demo');item('dataVaultLintMocs').setProperty('text','MOC.md')
            item('dataVaultLintPlanned').setProperty('text',json.dumps(self.config['planned_links']))
            click('dataVaultLintScan');report=variant(root.property('lintReport'));self.assertEqual(report['status'],'VAULT_LINT_REPORT')
            view.resize(520,740);QTest.qWait(20)
            item('dataVaultLintDecision').setProperty('text','Retain as a proposal')
            click('dataVaultLintAccept0');self.assertEqual(variant(root.property('lintReport'))['review_decisions'][0]['state'],'ACCEPTED_PROPOSAL')
            click('dataVaultLintSource0');self.assertEqual(variant(root.property('previewDocument'))['source'],str(self.notes/'A.md'))
            root.openVaultLint();click('dataVaultLintHistory');self.assertEqual(len(variant(root.property('lintHistory'))),1)
            dialog=item('dataVaultLintDialog');self.assertTrue(dialog.property('visible'))
            root.setVisible(False);self.app.processEvents();self.assertFalse(dialog.property('visible'))
            root.setVisible(True);root.openVaultLint();self.app.processEvents();self.assertTrue(dialog.property('visible'))
            root.setProperty('host',None);self.app.processEvents();self.assertFalse(dialog.property('visible'))
            self.assertEqual(variant(root.property('lintReport')),{'findings':[]})
            self.assertEqual(self.app.platformName(),'offscreen')
        finally:
            view.close();view.setSource(QUrl());delete(view);delete(host)
            QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete);self.app.processEvents()


if __name__=='__main__':unittest.main()
