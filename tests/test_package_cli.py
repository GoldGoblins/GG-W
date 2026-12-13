"""CLI package rendering and context dispatch; no provider or user state."""
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

PROJECT = next(p for p in Path(__file__).resolve().parents
               if (p / 'backend/gpt_memory_commands.py').is_file())
SOURCE = Path(os.environ.get('GG_PACKAGE_CLI_SOURCE', PROJECT / 'backend/gpt_memory_commands.py'))


def row(name='shared', root='owned/one', **values):
    item = dict(name=name, root=root, format='skill', artifact_kind='SKILL',
                content_kind='SKILL', version={'declared': '1.2', 'status': 'DECLARED', 'loaded': None},
                provider='provider-one', task='task-one', supported_engines=['GPTUI'],
                stages={'loading': {'status': 'UNKNOWN'}, 'integration': {'status': 'UNKNOWN'}})
    item.update(values)
    return item


class PackageCliTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location('owned_package_commands', SOURCE)
        cls.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.module)

    def invoke(self, command, rows, context=None, omissions=None):
        from backend import workbench_registry
        with patch.object(workbench_registry, 'package_catalog',
                          return_value={'packages': rows, 'omissions': omissions or []}, create=True) as catalog:
            with patch.object(workbench_registry, 'save_state', side_effect=AssertionError('listing wrote state')):
                output = self.module.run(command, package_context=context) if context is not None else self.module.run(command)
        catalog.assert_called_once_with(context)
        return output

    def test_same_name_different_origin_task_and_motor_are_not_collapsed(self):
        output = self.invoke('/skills', [row(), row(root='owned/two', provider='provider-two',
                               task='task-two', supported_engines=['GROK'])])
        for expected in ['2 packages', 'source=owned/one', 'source=owned/two', 'task=task-one',
                         'task=task-two', "['GPTUI']", "['GROK']"]:
            self.assertIn(expected, output)
        self.assertNotIn('READY', output)

    def test_runtime_context_is_forwarded_without_becoming_loaded_evidence(self):
        context = {'engine': 'GPTUI', 'sources': [{'path': 'owned/runtime', 'format': 'skill'}]}
        output = self.invoke('/skills', [row()], context)
        self.assertIn('engine=GPTUI', output)
        self.assertIn('loaded=UNKNOWN', output)
        self.assertIn('integration=UNKNOWN', output)

    def test_plugins_filter_manifest_packages_not_transport_directories(self):
        plugin = row(name='real-plugin', root='owned/plugin', format='codex-plugin',
                     artifact_kind='PLUGIN', content_kind='PLUGIN')
        output = self.invoke('/plugins', [row(), plugin])
        self.assertIn('1 packages', output)
        self.assertIn('real-plugin', output)
        self.assertNotIn('source=owned/one', output)
        self.assertNotIn('cache,', output)

    def test_actual_catalog_format_names_are_used_without_reclassifying_profiles(self):
        skill = row(artifact_kind='INSTRUCTION_PACKAGE', content_kind='SKILL', format='SKILL')
        plugin = row(name='native-plugin', artifact_kind='EXTENSION_MANIFEST',
                     content_kind='PLUGIN', format='CODEX_PLUGIN')
        profile = row(name='profile', artifact_kind='PROFILE_MANIFEST',
                      content_kind='UNKNOWN', format='GG_PROFILE')
        output = self.invoke('/plugins', [skill, plugin, profile])
        self.assertIn('native-plugin', output)
        self.assertNotIn('- shared', output)
        self.assertNotIn('- profile', output)
        output = self.invoke('/skills', [skill, plugin, profile])
        self.assertIn('- shared', output)
        self.assertNotIn('- profile', output)
        self.assertNotIn('- native-plugin', output)

    def test_source_and_task_query_selects_after_full_row_discovery(self):
        rows = [row(root='owned/one'), row(root='owned/two', task='another-task')]
        output = self.invoke('/skills owned/two', rows)
        self.assertIn('1 packages', output)
        self.assertIn('source=owned/two', output)
        self.assertNotIn('source=owned/one', output)
        output = self.invoke('/skills another-task', rows)
        self.assertIn('1 packages', output)

    def test_missing_version_and_list_omissions_remain_explicit(self):
        output = self.invoke('/skills', [row(version={'declared': None})],
                             omissions=[{'code': 'SOURCE_BUDGET'}])
        self.assertIn('version=UNKNOWN', output)
        self.assertIn('discovery is partial', output)
        self.assertIn('separate evidence', output)

    def test_content_and_management_are_searchable_and_explicit_declarations(self):
        output = self.invoke('/skills local_variant', [row(content_kind='COURSE', management='LOCAL_VARIANT')])
        self.assertIn('1 packages', output)
        self.assertIn('management=LOCAL_VARIANT', output)
        self.assertIn('SKILL/COURSE', output)
        output = self.invoke('/skills course', [row(content_kind='COURSE', management='UPSTREAM_MANAGED')])
        self.assertIn('1 packages', output)
        self.assertIn('management=UPSTREAM_MANAGED', output)
        self.assertIn('loaded=UNKNOWN', output)

    def test_large_list_is_bounded_but_query_can_reach_later_rows(self):
        rows = [row(name='skill-' + str(i), root='owned/' + str(i)) for i in range(150)]
        output = self.invoke('/skills', rows)
        self.assertIn('Omitted ', output)
        self.assertLess(len(output), 6400)
        output = self.invoke('/skills skill-149', rows)
        self.assertIn('skill-149', output)
        self.assertIn('source=owned/149', output)

    def test_control_characters_do_not_become_terminal_escape_sequences(self):
        output = self.invoke('/skills', [row(name='bad\x1b[31m\nname')])
        self.assertNotIn('\x1b', output)
        self.assertIn('bad [31m name', output)

    def test_unicode_terminal_and_bidi_controls_are_removed(self):
        output = self.invoke('/skills', [row(name='before\u009b31m\u202eafter')])
        self.assertNotIn('\u009b', output)
        self.assertNotIn('\u202e', output)
        self.assertIn('before 31m after', output)

    def test_native_profile_and_plugin_roles_cannot_be_overridden_by_content_kind(self):
        profile = row(name='profile-as-skill', format='GG_PROFILE',
                      artifact_kind='PROFILE_MANIFEST', content_kind='SKILL')
        plugin = row(name='plugin-as-skill', format='CODEX_PLUGIN',
                     artifact_kind='EXTENSION_MANIFEST', content_kind='SKILL')
        output = self.invoke('/skills', [profile, plugin])
        self.assertIn('0 packages', output)
        self.assertNotIn('- profile-as-skill', output)
        self.assertNotIn('- plugin-as-skill', output)
        output = self.invoke('/plugins', [profile, plugin])
        self.assertIn('1 packages', output)
        self.assertIn('- plugin-as-skill', output)

    def test_catalog_error_is_visible_and_does_not_fall_back_to_fake_names(self):
        from backend import workbench_registry
        with patch.object(workbench_registry, 'package_catalog', side_effect=OSError('owned'), create=True):
            self.assertEqual(self.module.run('/plugins'), '[GPT plugins] package inventory unavailable')

    def test_real_catalog_and_cli_share_source_task_and_manifest_identity(self):
        from backend.test_artifact_budget import ArtifactBudget
        import backend
        catalog_path = Path(os.environ.get('GG_PACKAGE_CLI_CATALOG_SOURCE',
                            PROJECT / 'backend/workbench_registry.py'))
        spec = importlib.util.spec_from_file_location('owned_actual_package_catalog', catalog_path)
        registry = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(registry)
        if not hasattr(registry, 'package_catalog'):
            self.skipTest('The isolated catalog dependency has not been supplied')
        with tempfile.TemporaryDirectory(prefix='gg-package-cli-integration-') as outer:
            with ArtifactBudget(Path(outer)) as budget:
                project = budget.path / 'project'
                project.mkdir()
                sources = []
                for name, task in [('one', 'alpha'), ('two', 'beta')]:
                    root = project / name
                    root.mkdir()
                    (root / 'SKILL.md').write_text('---\nname: Shared\ndescription: Owned\nversion: "1.0"\n---\n', encoding='utf-8')
                    sources.append({'path': str(root), 'format': 'skill', 'task': task,
                                    'provider': 'Local', 'supported_engines': ['GPTUI']})
                plugin = project / 'plugin'
                (plugin / '.codex-plugin').mkdir(parents=True)
                (plugin / '.codex-plugin/plugin.json').write_text(json.dumps(
                    {'name': 'Real native package', 'version': '2.0'}), encoding='utf-8')
                sources.append({'path': str(plugin), 'format': 'codex-plugin', 'provider': 'Local'})
                context = {'project_root': str(project), 'include_bundled': False,
                           'engine': 'GPTUI', 'sources': sources}
                with patch.object(backend, 'workbench_registry', registry):
                    with patch.dict(sys.modules, {'backend.workbench_registry': registry}):
                        output = self.module.run('/skills', package_context=context)
                        self.assertIn('2 packages', output)
                        self.assertIn('task=alpha', output)
                        self.assertIn('task=beta', output)
                        self.assertIn(str(project / 'one'), output)
                        self.assertIn(str(project / 'two'), output)
                        self.assertNotIn('READY', output)
                        output = self.module.run('/plugins', package_context=context)
                        self.assertIn('1 packages', output)
                        self.assertIn('Real native package', output)
                        self.assertIn('loaded=UNKNOWN', output)
                budget.check_budget()


if __name__ == '__main__':
    unittest.main()
