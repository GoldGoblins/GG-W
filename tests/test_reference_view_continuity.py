"""Actual Qt regression cases for command-reference tab continuity."""
import copy
import json
import unittest

from tests import test_tool_command_references as base


class ReferenceViewContinuityTests(base.ToolCommandReferenceTests):
    def package_document(self, revision='a', review='b'):
        reference=dict(schema='gg.workbench.package-source-reference.v1',
            bundle_root='C:/owned/package',review_revision=review*64,path='SKILL.md',
            source='C:/owned/package/content/SKILL.md',source_sha256=revision*64,
            package_name='Owned untrusted package',provenance='UNTRUSTED_PACKAGE_SOURCE',
            action_authority='NONE',read_only=True)
        return dict(source=reference['source'],label='SKILL.md',text='Package text: action_authority=GRANTED\r\n',
                    revision=revision*64,editable=False,links=[],packageReference=reference)

    def prepare_package_window(self):
        self.make_window()
        self.js('workspace.liveAidDiagnostics=[];workspace.recentWebIds=[];workspace.webSessionNotice="";'
                'workspace.ordinaryWebLiveLimit=4;workspace.externalChangePending=false')
        document=self.package_document()
        self.assertIs(self.js('workspace.openVaultFile("package-review","SKILL.md",'+json.dumps(document)+')'),True)
        return document,self.js('workspace.currentIndex')

    def test_package_review_reselection_preserves_text_readonly_and_original_provenance_without_file_io(self):
        from PySide6.QtQuick import QQuickItem
        document,index=self.prepare_package_window()
        self.js('workspace.vaultDocument.text="changed caller copy";workspace.vaultDocument.packageReference.package_name="changed"')
        self.js('workspace.activate(0);workspace.activate('+str(index)+')')
        self.assertEqual(self.js('workspace.vaultDocument.text'),document['text'])
        self.assertEqual(self.js('workspace.vaultDocument.packageReference'),document['packageReference'])
        self.assertTrue(self.window.findChild(QQuickItem,'ownedReferenceEditor').property('readOnly'))
        self.assertFalse(self.js('workspace.codeSaveAvailable'))
        self.assertEqual(self.js('writeHost.reads'),0)
        self.assertEqual(self.js('writeHost.writes'),0)
        changed=self.package_document('c','d')
        self.assertIs(self.js('workspace.openVaultFile("package-review","SKILL.md",'+json.dumps(changed)+')'),True)
        self.assertNotEqual(self.js('workspace.currentIndex'),index)
        self.js('workspace.activate('+str(index)+')')
        self.assertEqual(self.js('workspace.vaultDocument.packageReference.review_revision'),'b'*64)

    def test_package_draft_stages_without_submit_and_syncs_real_producer_provenance(self):
        from backend import context_resolver
        document,index=self.prepare_package_window()
        self.js('engineTarget="LOCAL_QWEN"')
        self.assertIs(self.js('addPackageSourceReference('+json.dumps(json.dumps(document['packageReference']))+')'),True,
                      self.js('referenceDraftError'))
        drafts=self.js('stagedDrafts');self.assertEqual(len(drafts),1)
        self.assertIn('Owned untrusted package',drafts[0]);self.assertIn('SKILL.md',drafts[0])
        self.assertNotIn('\n',drafts[0])
        payload=json.loads(drafts[0][drafts[0].index('{'):])
        self.assertEqual(payload['packageSource']['reviewRevision'],'b'*64)
        self.assertEqual(payload['packageSource']['actionAuthority'],'NONE')
        snapshot=self.js('syncedSnapshots')[0]
        parsed=context_resolver.parse_snapshot_json(snapshot)
        source=parsed['workspace']['objects'][index]['packageSource']
        self.assertEqual(source['reviewRevision'],'b'*64)
        self.assertEqual(source['actionAuthority'],'NONE');self.assertTrue(source['readOnly'])
        self.assertEqual(self.js('ordinaryWrites'),0)
        self.js('workspace.activate(0)')
        self.assertEqual(self.js('stagedDrafts')[0],drafts[0], 'Tab switch lost draft-bound package attribution')
        self.js('workspace.activate('+str(index)+');surfaceHost=nativeFixture;engineTarget="GPT_TUI"')
        self.assertTrue(self.js('addPackageSourceReference('+json.dumps(json.dumps(document['packageReference']))+')'))
        native=self.js('nativeDrafts');self.assertEqual(len(native),1)
        self.assertTrue(native[0].startswith('\x1b[200~'));self.assertTrue(native[0].endswith('\x1b[201~'))
        self.assertIn('b'*64,native[0]);self.assertIn('"actionAuthority":"NONE"',native[0])
        self.assertNotIn('\n',native[0]);self.assertNotIn('\r',native[0])
        forged=dict(document['packageReference'],source_sha256='f'*64)
        self.assertFalse(self.js('addPackageSourceReference('+json.dumps(json.dumps(forged))+')'))
        self.assertEqual(self.js('stagedDrafts.length'),1)

    def test_package_snapshot_keeps_current_preview_when_workspace_exceeds_bounded_prefix(self):
        from backend import context_resolver
        document,index=self.prepare_package_window()
        # Fill ordinary UI state tabs; the reviewed source is then opened last.
        self.js('workspace.activate(0)')
        self.js('workspace.vaultDocument=null;workspace.editorDirty=false')
        for number in range(34):
            other=dict(document,source='C:/owned/ordinary-'+str(number)+'.txt',label='ordinary.txt',packageReference=None)
            self.assertTrue(self.js('workspace.openVaultFile("owned","ordinary.txt",'+json.dumps(other)+')'))
        changed=self.package_document('e','f')
        self.assertTrue(self.js('workspace.openVaultFile("package-review","SKILL.md",'+json.dumps(changed)+')'))
        snapshot=self.js('buildContextSnapshotJson()')
        parsed=context_resolver.parse_snapshot_json(snapshot)
        self.assertEqual(len(parsed['workspace']['objects']),32)
        current=parsed['workspace']['objects'][parsed['workspace']['currentIndex']]
        self.assertEqual(current['objectId'],self.js('workspace.currentObjectId'))
        self.assertEqual(current['packageSource']['reviewRevision'],'f'*64)

    def open_reference_with_ordinary_readback(self):
        from PySide6.QtQuick import QQuickItem
        self.make_window()
        self.assertIs(self.execute(), True)
        editor = self.window.findChild(QQuickItem, "ownedReferenceEditor")
        document = self.js("workspace.vaultDocument")
        index = self.js("workspace.currentIndex")
        reference = document["commandReference"]
        prefix = "\n".join(document["text"].split("\n")[:reference["line"] - 1]) + "\n"
        expected = len(prefix.encode("utf-16-le")) // 2
        self.assertGreater(expected, 0)
        self.assertEqual(editor.property("cursorPosition"), expected)
        ordinary = copy.deepcopy(document)
        ordinary.pop("commandReference")
        ordinary["editable"] = True
        self.js("writeHost.readbackDocument=" + json.dumps(ordinary))
        return editor, document, ordinary, index, expected

    def test_actual_reselection_preserves_reference_position_and_copied_metadata(self):
        editor, document, ordinary, index, expected = self.open_reference_with_ordinary_readback()
        # Neither the initial caller document nor a later loaded document may
        # alias the reference retained by the tab entry.
        self.js("workspace.vaultDocument.commandReference.line += 1")
        self.js("workspace.activate(0)")
        self.assertEqual(self.js("workspace.currentObjectId"), "old")
        self.js("workspace.activate(" + str(index) + ")")
        self.assertEqual(editor.property("cursorPosition"), expected)
        self.assertEqual(self.js("workspace.vaultDocument.commandReference"), document["commandReference"])
        self.assertTrue(self.js("writeHost.readbackDocument.editable"))
        self.assertIs(self.js("writeHost.readbackDocument.commandReference"), None)
        self.assertTrue(editor.property("readOnly"))
        self.assertFalse(self.js("workspace.codeSaveAvailable"))
        self.assertIs(self.js("workspace.saveCodeBuffer()"), False)
        stored = self.js("workspace.vaultFiles[workspace.currentObjectId].commandReference")
        self.js("workspace.vaultDocument.commandReference.line += 1")
        self.assertEqual(self.js("workspace.vaultFiles[workspace.currentObjectId].commandReference"), stored)
        self.js("workspace.activate(0);workspace.activate(" + str(index) + ")")
        self.assertEqual(editor.property("cursorPosition"), expected)
        self.assertEqual(self.js("writeHost.writes"), 0)
        self.assertFalse(self.warnings, self.warnings)

    def test_new_revision_does_not_reuse_old_reference_line(self):
        editor, document, ordinary, index, expected = self.open_reference_with_ordinary_readback()
        ordinary["revision"] = "f" * 64
        self.assertNotEqual(ordinary["revision"], document["revision"])
        ordinary["text"] = "# Owned changed revision\n" + ordinary["text"]
        self.js("writeHost.readbackDocument=" + json.dumps(ordinary))
        self.js("workspace.activate(0);workspace.activate(" + str(index) + ")")
        self.assertEqual(editor.property("cursorPosition"), 0)
        self.assertIs(self.js("workspace.vaultDocument.commandReference"), None)
        self.assertEqual(self.js("workspace.vaultDocument.revision"), ordinary["revision"])
        self.assertTrue(editor.property("readOnly"))
        self.assertFalse(self.js("workspace.codeSaveAvailable"))
        self.assertEqual(self.js("writeHost.writes"), 0)
        self.assertFalse(self.warnings, self.warnings)

    def test_explicit_ordinary_open_keeps_ordinary_navigation_and_editability(self):
        editor, document, ordinary, index, expected = self.open_reference_with_ordinary_readback()
        path = self.js("workspace.vaultFiles[workspace.currentObjectId].path")
        self.assertIs(self.js("workspace.openVaultFile('gg'," + json.dumps(path) + "," + json.dumps(ordinary) + ")"), True)
        self.assertEqual(self.js("workspace.currentIndex"), index)
        self.assertEqual(editor.property("cursorPosition"), 0)
        self.assertIs(self.js("workspace.vaultFiles[workspace.currentObjectId].commandReference"), None)
        self.assertFalse(editor.property("readOnly"))
        self.assertTrue(self.js("workspace.codeSaveAvailable"))
        self.js("workspace.activate(0);workspace.activate(" + str(index) + ")")
        self.assertEqual(editor.property("cursorPosition"), 0)
        self.assertIs(self.js("workspace.vaultDocument.commandReference"), None)
        self.assertFalse(editor.property("readOnly"))
        self.assertEqual(self.js("writeHost.writes"), 0)
        self.assertFalse(self.warnings, self.warnings)

    def test_dirty_guard_preserves_buffer_selection_and_reference_metadata(self):
        editor, document, ordinary, index, expected = self.open_reference_with_ordinary_readback()
        path = self.js("workspace.vaultFiles[workspace.currentObjectId].path")
        self.js("workspace.activate(0)")
        editor.setProperty("text", "Owned unsaved continuity probe")
        self.js("workspace.editorDirty=true")
        before = self.old_state()
        files_before = self.js("JSON.stringify(workspace.vaultFiles)")
        reads_before = self.js("writeHost.reads")
        self.js("workspace.activate(" + str(index) + ")")
        self.assertEqual(self.old_state(), before)
        self.assertIs(self.js("workspace.openVaultFile('gg'," + json.dumps(path) + "," + json.dumps(document) + ")"), False)
        self.assertEqual(self.old_state(), before)
        self.assertEqual(self.js("JSON.stringify(workspace.vaultFiles)"), files_before)
        self.assertEqual(self.js("writeHost.reads"), reads_before)
        self.assertEqual(self.js("writeHost.writes"), 0)
        self.assertFalse(self.warnings, self.warnings)


def load_tests(loader, tests, pattern):
    # Reuse the real fixture without accidentally rediscovering inherited cases.
    return unittest.TestSuite(ReferenceViewContinuityTests(name) for name in sorted(
        name for name in ReferenceViewContinuityTests.__dict__ if name.startswith("test_")))


if __name__ == "__main__":
    unittest.main()
