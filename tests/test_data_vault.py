import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest import mock

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('QT_QUICK_BACKEND', 'software')

from PySide6.QtCore import QObject, QUrl, Slot
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtTest import QTest

from backend import data_vault, desktop_settings
from backend.application_paths import PROJECT_ROOT, expose_directory
from backend.chat_surface_host import ChatSurfaceHost


class VaultHost(ChatSurfaceHost):
    def __init__(self, mount):
        QObject.__init__(self)
        self.mount = mount
        self.chat_writes = []

    def _dataVaultFolders(self):
        return [str(self.mount)]

    @Slot(str, result=bool)
    def startChatTerminal(self, _terminal_id):
        return False

    @Slot(result=str)
    def cryptoRailStatus(self):
        return '{}'

    @Slot(str, result=str)
    def readScratchFile(self, _file_name):
        return ''

    @Slot(str, str, result=str)
    def saveScratchFile(self, _file_name, _text):
        return ''

    @Slot(str)
    def watchLivePath(self, _path):
        pass

    @Slot(result=str)
    def listSiteFiles(self):
        return '[]'

    @Slot(result=str)
    def preferredSiteFile(self):
        return ''

    def _write_chat_terminal(self, terminal_id, data, *, user_input, terminal_reply=False):
        self.chat_writes.append((terminal_id, data, user_input))
        return True


class DataVaultTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QGuiApplication.instance() or QGuiApplication([])

    def setUp(self):
        directory = self.enterContext(TemporaryDirectory(prefix='gg-datavalv-'))
        self.vault = Path(directory) / 'Arbete ÅÄÖ'
        self.vault.mkdir()
        (self.vault / 'Notes').mkdir()
        (self.vault / '.obsidian').mkdir()
        self.original = self.vault / 'Notes' / 'Plan.md'
        self.original.write_bytes(b'\xef\xbb\xbfPlan\r\n[[Beslut|Beslutet]]\r\n[Underlag](Underlag%20GG.md)\r\n')
        (self.vault / 'Beslut.md').write_text('Originalbeslut', encoding='utf-8')
        (self.vault / 'Underlag GG.md').write_text('Originalunderlag', encoding='utf-8')
        (self.vault / 'credentials.json').touch()
        self.entries = data_vault.roots([str(self.vault)])
        self.branch = next(key for key in self.entries if key.startswith('folder-'))

    def test_mount_uses_the_existing_windows_path_and_normal_settings(self):
        self.assertEqual(data_vault.select_folder(self.vault.as_uri()), str(self.vault))
        config = self.vault.parent / 'settings.json'
        desktop_settings.save_settings({'dataVaultFolders': [str(self.vault), str(self.vault)]}, config)
        self.assertEqual(desktop_settings.load_settings(config)['dataVaultFolders'], [str(self.vault)])
        root = data_vault.list_folder(self.entries, self.branch, '')
        self.assertEqual([row['label'] for row in root['rows']], ['Notes', 'Beslut.md', 'Underlag GG.md'])
        with self.assertRaises(ValueError):
            data_vault.select_folder('file://other-server/share')

    def test_link_navigation_save_and_conflict_use_original_files(self):
        (self.vault / 'Roadmap v1.2.md').write_text('Versionsplan', encoding='utf-8')
        self.assertEqual(data_vault.follow_link(
            self.entries, self.branch, 'Notes/Plan.md', 'Roadmap v1.2', True), 'Roadmap v1.2.md')
        file = data_vault.read_file(self.entries, self.branch, 'Notes/Plan.md')
        self.assertEqual(file['source'], str(self.original))
        self.assertEqual([link['label'] for link in file['links']], ['Beslutet', 'Underlag'])
        for link, expected in zip(file['links'], ('Beslut.md', 'Underlag GG.md'), strict=True):
            self.assertEqual(data_vault.follow_link(
                self.entries, self.branch, 'Notes/Plan.md', link['path'], link['wiki']), expected)
        updated = data_vault.save_file(self.entries, self.branch, 'Notes/Plan.md', file['revision'], 'Ny plan\n')
        self.assertEqual(self.original.read_bytes(), b'\xef\xbb\xbfNy plan\r\n')
        self.assertEqual(updated['text'], 'Ny plan\n')
        self.original.write_text('Sparat i Obsidian', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'Originalet har ändrats'):
            data_vault.save_file(self.entries, self.branch, 'Notes/Plan.md', updated['revision'], 'Skriv över')
        self.assertEqual(self.original.read_text(encoding='utf-8'), 'Sparat i Obsidian')
        self.assertEqual([p.name for p in self.original.parent.iterdir()], ['Plan.md'])

    def test_direct_and_linked_paths_respect_scope(self):
        outside = self.vault.parent / 'other'
        outside.mkdir()
        (outside / 'File.md').write_text('Utanför valt valv', encoding='utf-8')
        expose_directory(self.vault / 'other', outside)
        for name in ('../other/File.md', 'other/File.md', 'credentials.json', '.obsidian/plugin.json', 'Notes/Plan.md:secret'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                data_vault.read_file(self.entries, self.branch, name)
        with self.assertRaises(ValueError):
            data_vault.follow_link(self.entries, self.branch, 'Notes/Plan.md', '../../other/File.md', False)

    def test_mounting_a_parent_does_not_expose_private_runtime_as_an_alias(self):
        state = self.vault / 'Runtime'
        site = state / 'site'
        site.mkdir(parents=True)
        (site / 'index.html').write_text('SITE', encoding='utf-8')
        self.entries['site'] = ('SITE', site, None)
        with mock.patch.object(data_vault, 'STATE_ROOT', state):
            root = data_vault.list_folder(self.entries, self.branch, '')
            self.assertNotIn('Runtime', [row['label'] for row in root['rows']])
            with self.assertRaises(ValueError):
                data_vault.read_file(self.entries, self.branch, 'Runtime/site/index.html')
            self.assertEqual(data_vault.read_file(self.entries, 'site', 'index.html')['source'], str(site / 'index.html'))

    def test_chat_reference_inserts_a_draft_without_submitting_file_contents(self):
        host = VaultHost(self.vault)
        self.assertTrue(host.dataVaultDraftReference('ws.tui.gpt', self.branch, 'Notes/Plan.md'))
        terminal, payload, user_input = host.chat_writes[0]
        self.assertEqual(terminal, 'ws.tui.gpt')
        self.assertTrue(user_input)
        self.assertEqual(payload, '\x1b[200~ Arbetsfil i Datavalv ' + json.dumps(str(self.original), ensure_ascii=False) + ' \x1b[201~')
        self.assertFalse(host.dataVaultDraftReference('ws.tui.grok', self.branch, 'credentials.json'))
        self.assertEqual(len(host.chat_writes), 1)

    def test_qml_hands_off_to_code_and_saves_the_actual_file_through_the_host(self):
        host = VaultHost(self.vault)
        engine = QQmlEngine()
        engine.rootContext().setContextProperty('fixtureHost', host)
        location = QUrl.fromLocalFile(str(PROJECT_ROOT / 'qml' / 'DatavalvTest.qml'))
        component = QQmlComponent(engine)
        component.setData(b'''import QtQuick
import QtQuick.Controls
import "components"
ApplicationWindow {
    width: 760; height: 560; visible: true
    property var surfaceHost: fixtureHost
    WorkspaceSurface { id: workspace; anchors.fill: parent }
    DataVault {
        id: vault; width: 180; height: parent.height; host: fixtureHost
        onTextChosen: function(branch, path, document) { workspace.openVaultFile(branch, path, document) }
    }
    function browse(key) { vault.branch = key; vault.folder = "Notes"; vault.refresh() }
    function openPlan() { vault.openFile("Notes/Plan.md") }
    function savePlan() { workspace.saveCodeBuffer() }
    function followNote() { workspace.followVaultLink(workspace.vaultDocument.links[0]) }
    function lateLoads() { workspace.openSiteFile("index.html"); workspace.openScratchBuffer() }
}''', location)
        self.assertTrue(component.isReady(), [error.toString() for error in component.errors()])
        window = component.create()
        self.assertIsNotNone(window)
        try:
            QTest.qWait(30)
            window.browse(self.branch)
            self.assertEqual(window.findChild(QObject, 'dataVaultEntries').property('count'), 1)
            window.openPlan()
            QTest.qWait(30)
            workspace = window.findChild(QObject, 'workspaceSurface')
            self.assertEqual(workspace.property('hostKind'), 'CODE')
            self.assertEqual(workspace.property('currentObjectSourcePath'), str(self.original))
            editor = window.findChild(QObject, 'workspaceCodeEditor')
            self.assertTrue(editor.property('text').startswith('Plan\n'))
            window.lateLoads()
            self.assertEqual(workspace.property('currentObjectSourcePath'), str(self.original))
            self.assertTrue(editor.property('text').startswith('Plan\n'))
            window.followNote()
            self.assertEqual(editor.property('text'), 'Originalbeslut')
            window.openPlan()
            editor.setProperty('text', 'Sparat via GG AI Desktop\n')
            window.savePlan()
            self.assertEqual(self.original.read_text(encoding='utf-8-sig'), 'Sparat via GG AI Desktop\n')
        finally:
            window.close()
            window.deleteLater()
            engine.deleteLater()
            self.app.processEvents()
