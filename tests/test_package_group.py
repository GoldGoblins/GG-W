"""Actual staged registry -> preflight -> state/CLI coupling; no mock receipts."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from backend import workbench_registry as registry
from backend import research_workbench as research
from backend import gpt_memory_commands as commands
from backend.test_artifact_budget import ArtifactBudget


class PackageGroupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='gg-package-group-case-')
        self.addCleanup(self.temp.cleanup)
        self.budget = ArtifactBudget(Path(self.temp.name)).__enter__()
        self.addCleanup(self.budget.__exit__, None, None, None)
        self.project = self.budget.path / 'project'
        self.project.mkdir()
        self.root = self.project / 'one'
        self.root.mkdir()
        self.manifest = self.root / 'SKILL.md'
        self.manifest.write_text('---\nname: Shared\ndescription: Owned integration\nversion: "1.0"\nresources: ["attachment.txt"]\n---\n# Owned\n', encoding='utf-8')
        (self.root / 'attachment.txt').write_bytes(b'original owned attachment\r\n')
        self.context = {'project_root': str(self.project), 'include_bundled': False,
                        'engine': 'GPTUI', 'provider': 'Codex', 'task': 'owned integration',
                        'sources': [{'path': str(self.root), 'format': 'skill',
                                     'origin_urls': ['https://example.org/owned', 'https://example.net/mirror']} ]}
        self.state = self.budget.path / 'state' / 'registry.json'

    def row(self):
        return registry.package_catalog(self.context)['packages'][0]

    def ref(self):
        row = self.row()
        return {'id': row['id'], 'source_revision': row['source_revision']}

    def test_actual_snapshot_reopen_compare_and_hidden_resource_change(self):
        self.assertEqual(registry.package_catalog(self.context)['coverage']['10'],
                         'EXPLICIT_SOURCE_BOUND_BASELINE_API')
        self.assertEqual(registry.package_catalog(self.context)['coverage']['11'], 'LOCAL_TRANSFER_STATIC_AVAILABILITY')
        reference = self.ref()
        checked = research.package_preflight(reference, self.context)
        self.assertEqual(checked['status'], 'STATIC_REVIEW')
        self.assertEqual(len(checked['content_refs']), 2)
        self.assertEqual(checked['integration'], 'UNKNOWN')
        saved = registry.package_baseline_snapshot(reference, self.context, self.state)
        identity = saved['baseline_id']
        self.assertEqual(saved['baseline']['coverage'], 'COMPLETE_STATIC')
        raw = self.state.read_bytes()
        reopened = registry.load_state(self.state)
        self.assertIn(identity, reopened['packages']['baselines'])
        unchanged = registry.package_baseline_compare(identity, reference, self.context, self.state)
        self.assertEqual(unchanged['status'], 'UNCHANGED')
        self.assertFalse(unchanged['runtime_verified'])
        self.assertEqual(self.state.read_bytes(), raw)
        (self.root / 'attachment.txt').write_bytes(b'changed owned attachment\n')
        self.assertEqual(self.ref(), reference, 'The catalog must not pretend to hash unread attachments')
        changed = registry.package_baseline_compare(identity, reference, self.context, self.state)
        self.assertEqual(changed['status'], 'CHANGED')
        difference = next(x for x in changed['file_differences'] if x['path'] == 'attachment.txt')
        self.assertEqual(difference['comparison'], 'BYTE_CHANGED')
        self.assertEqual(self.state.read_bytes(), raw, 'Comparison mutated the baseline')

    def test_actual_stale_manifest_prevents_snapshot_and_preserves_state(self):
        reference = self.ref()
        registry.package_baseline_snapshot(reference, self.context, self.state)
        raw = self.state.read_bytes()
        self.manifest.write_text(self.manifest.read_text(encoding='utf-8') + '\nChanged manifest\n', encoding='utf-8')
        with self.assertRaises(ValueError):
            registry.package_baseline_snapshot(reference, self.context, self.state)
        self.assertEqual(self.state.read_bytes(), raw)

    def test_actual_missing_resource_remains_partial_through_reopen_and_compare(self):
        (self.root / 'attachment.txt').unlink()
        reference = self.ref()
        checked = research.package_preflight(reference, self.context)
        self.assertEqual(checked['status'], 'INCOMPLETE')
        self.assertEqual(next(x for x in checked['content_refs'] if x['path'] == 'attachment.txt')['status'], 'MISSING')
        saved = registry.package_baseline_snapshot(reference, self.context, self.state)
        self.assertEqual(saved['baseline']['coverage'], 'PARTIAL')
        compared = registry.package_baseline_compare(saved['baseline_id'], reference, self.context, self.state)
        self.assertEqual(compared['status'], 'INCOMPLETE')
        self.assertFalse(compared['runtime_verified'])

    def test_explicit_moved_package_compare_preserves_origin_and_does_not_update_variant(self):
        saved = registry.package_baseline_snapshot(self.ref(), self.context, self.state)
        raw = self.state.read_bytes()
        incoming = self.project / 'incoming'
        incoming.mkdir()
        (incoming / 'SKILL.md').write_text(self.manifest.read_text(encoding='utf-8').replace('"1.0"', '"2.0"'), encoding='utf-8')
        (incoming / 'attachment.txt').write_bytes(b'incoming owned attachment\n')
        self.context['sources'][0]['path'] = str(incoming)
        compared = registry.package_baseline_compare(saved['baseline_id'], self.ref(), self.context, self.state)
        self.assertTrue(compared['reference_changed'])
        self.assertEqual(compared['status'], 'CHANGED')
        self.assertIn('version', compared['metadata_changes'])
        self.assertEqual(self.state.read_bytes(), raw)
        urls = {x['value'] for x in saved['baseline']['declaration']['origins'] if x['kind'] == 'DECLARED_URL'}
        self.assertEqual(urls, {'https://example.org/owned', 'https://example.net/mirror'})
        self.assertEqual((self.root / 'attachment.txt').read_bytes(), b'original owned attachment\r\n')

    def test_real_cli_identity_and_reset_keep_baselines_inert(self):
        reference = self.ref()
        saved = registry.package_baseline_snapshot(reference, self.context, self.state)
        two = self.project / 'two'
        two.mkdir()
        (two / 'SKILL.md').write_bytes(self.manifest.read_bytes())
        (two / 'attachment.txt').write_bytes(b'two')
        self.context['sources'].append({'path': str(two), 'format': 'skill', 'task': 'second role'})
        text = commands.run('/skills', package_context=self.context)
        self.assertIn('2 packages', text)
        self.assertIn('second role', text)
        self.assertIn(str(two), text)
        reset = registry.reset_state(self.state)
        self.assertIn(saved['baseline_id'], reset['packages']['baselines'])
        self.assertNotIn(reference['id'], reset['enabled'])
        self.assertFalse(registry.package_baselines(self.state)['runtime_verified'])

    def test_unavailable_write_lock_preserves_previously_saved_baselines(self):
        registry.package_baseline_snapshot(self.ref(), self.context, self.state)
        before = self.state.read_bytes()
        (self.root / 'attachment.txt').write_bytes(b'another observed version')
        original_open = Path.open
        lock = self.state.with_name(self.state.name + '.lock')
        def opening(path, *args, **kwargs):
            if path == lock:
                raise PermissionError('Owned lock unavailable')
            return original_open(path, *args, **kwargs)
        failure = None
        with patch.object(Path, 'open', opening):
            try:
                registry.package_baseline_snapshot(self.ref(), self.context, self.state)
            except OSError as error:
                failure = error
        self.assertEqual(self.state.read_bytes(), before, 'A failed write-lock acquisition still published state')
        self.assertIsNotNone(failure, 'The caller received no lock failure')


if __name__ == '__main__':
    unittest.main()
