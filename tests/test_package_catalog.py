"""Passive package inventory contract; ordinary portable unittest, no provider."""
from __future__ import annotations
from contextlib import ExitStack
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

PROJECT = next(p for p in Path(__file__).resolve().parents if (p/'backend/workbench_registry.py').is_file())
if str(PROJECT) not in sys.path: sys.path.insert(0, str(PROJECT))
from backend.test_artifact_budget import ArtifactBudget
SOURCE = Path(os.environ.get('GG_PACKAGE_CATALOG_TEST_SOURCE', PROJECT/'backend/workbench_registry.py'))
MEASUREMENTS = {}


class PackageCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location('owned_package_registry', SOURCE)
        cls.registry = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.registry)

    def setUp(self):
        self.contexts = ExitStack(); self.addCleanup(self.contexts.close)
        outer = self.contexts.enter_context(tempfile.TemporaryDirectory(prefix='gg-package-catalog-case-'))
        self.budget = self.contexts.enter_context(ArtifactBudget(Path(outer)))
        self.project = self.budget.path/'project'; self.project.mkdir()
        self.context = {'project_root': self.project, 'include_bundled': False, 'sources': []}

    def tearDown(self): self.budget.check_budget()

    def test_declared_component_owner_and_versions_are_not_motor_context(self):
        source = self.skill(publisher='Community studio', maintainer='Component team',
                            maintenance='Maintained upstream', version_requirements=['Python >=3.11'])
        row = self.catalog([source], provider='Motor provider')['packages'][0]
        self.assertEqual(row['publisher'], 'Community studio')
        self.assertEqual(row['maintainer'], 'Component team')
        self.assertEqual(row['version_requirements'], ['Python >=3.11'])
        self.assertEqual(row['provider'], 'Motor provider')
        previous = row['source_revision']
        source = self.skill(publisher='Different publisher')
        changed = self.catalog([source], provider='Motor provider')['packages'][0]
        self.assertEqual(changed['id'], row['id'])
        self.assertNotEqual(changed['source_revision'], previous)
        unknown = self.catalog([self.skill()], provider='Not a publisher')['packages'][0]
        self.assertNotIn('publisher', unknown)
        self.assertNotIn('maintenance', unknown)

    def test_overlong_version_constraints_are_unknown_instead_of_changing_the_constraint(self):
        row = self.catalog([self.skill(version_requirements=['a'*512+'x', 'a'*512+'y'])])['packages'][0]
        self.assertNotIn('version_requirements', row)
        self.assertIn('COMPONENT_METADATA_UNSUPPORTED', row['findings'])
        invalid = self.catalog([self.skill(publisher='Owner\x00name', version_requirements=['SDK\x00v2'])])['packages'][0]
        self.assertNotIn('publisher', invalid)
        self.assertNotIn('version_requirements', invalid)
        for builtin in self.registry.BUILTIN_EXTENSIONS:
            self.assertEqual(builtin['publisher'], 'GoldGoblins')
            self.assertEqual(builtin['maintainer'], 'GoldGoblins')

    def write(self, relative, body):
        path = self.project/relative; path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body if isinstance(body, bytes) else body.encode('utf-8'))
        return path

    def skill(self, relative='package', **metadata):
        fields = {'name': 'Same name', 'description': 'Owned purpose', **metadata}
        body = '---\n'+'\n'.join(key+': '+json.dumps(value) for key,value in fields.items())+'\n---\n# Owned instruction\n'
        self.write(relative+'/SKILL.md', body)
        return {'path': str(self.project/relative), 'format': 'skill'}

    def plugin(self, relative='plugin', **metadata):
        self.write(relative+'/.codex-plugin/plugin.json', json.dumps({
            'name': 'Native plugin', 'version': '2.0', 'description': 'Known manifest', **metadata}))
        return {'path': str(self.project/relative), 'format': 'codex-plugin'}

    def catalog(self, sources=None, **context):
        return self.registry.package_catalog({**self.context,
            'sources': sources if sources is not None else self.context['sources'], **context})

    def test_public_api_returns_real_skill_and_never_claims_readiness(self):
        item = self.skill(version='1.2')
        result = self.catalog([item]); row = result['packages'][0]
        self.assertEqual(row['name'], 'Same name')
        self.assertEqual(row['purpose'], 'Owned purpose')
        self.assertEqual(row['version'], {'declared': '1.2', 'status': 'DECLARED', 'loaded': None})
        self.assertEqual(row['stages']['artifact']['status'], 'PRESENT')
        self.assertEqual(row['stages']['discovery']['status'], 'CATALOG_DETECTED')
        for stage in ('installation','loading','integration'):
            self.assertEqual(row['stages'][stage]['status'], 'UNKNOWN')
        self.assertFalse(row['executed']); self.assertEqual(result['action_authority'], 'NONE')

    def test_missing_version_and_declared_resource_are_distinct_from_readable_instruction(self):
        item = self.skill(resources=['missing.py'])
        row = self.catalog([item])['packages'][0]
        self.assertEqual(row['version']['status'], 'MISSING')
        self.assertEqual(row['instructions'], [{'path':'SKILL.md','status':'PRESENT'}])
        self.assertEqual(row['declared_resources'][0]['status'], 'MISSING')
        self.assertIn('VERSION_NOT_DECLARED', row['findings'])
        self.assertIn('DECLARED_RESOURCE_MISSING', row['findings'])

    def test_native_manifest_skills_apps_and_inline_hooks_are_only_declarations(self):
        item = self.plugin(skills='./skills/', apps='./.app.json', hooks={'owned': {'command': 'DO_NOT_RUN'}})
        self.write('plugin/skills/example/SKILL.md', '---\nname: child\n---\n')
        self.write('plugin/.app.json', '{"apps":{"owned":{"secret":"DO_NOT_READ_APP_CONTENT"}}}')
        row = self.catalog([item])['packages'][0]
        self.assertEqual(row['artifact_kind'], 'EXTENSION_MANIFEST')
        self.assertEqual(row['content_kind'], 'PLUGIN')
        self.assertEqual([(r['path'],r['status']) for r in row['declared_resources']],
                         [('skills','PRESENT'),('.app.json','PRESENT')])
        self.assertEqual(row['stages']['integration']['status'], 'UNKNOWN')
        self.assertNotIn('DO_NOT_READ_APP_CONTENT', json.dumps(row))

    def test_gg_profile_manifest_preserves_requirements_and_instruction_inventory(self):
        self.write('profile/INSTRUKTIONER.txt', 'Owned')
        self.write('profile/MANIFEST.json', json.dumps({'package_name':'Profile', 'version':'2.0',
            'package_type':'complete_replacement_package', 'required_capabilities':['Web Search'],
            'files':[{'path':'INSTRUKTIONER.txt','bytes':5}]}))
        row = self.catalog([{'path':str(self.project/'profile'),'format':'gg-profile'}])['packages'][0]
        self.assertEqual(row['name'], 'Profile')
        self.assertEqual(row['requirements'], ['Web Search'])
        self.assertEqual(row['content_kind'], 'UNKNOWN')
        self.assertEqual(row['instructions'], [{'path':'INSTRUKTIONER.txt','status':'PRESENT'}])

    def test_name_collisions_keep_origin_task_engine_and_variants_separate(self):
        one = self.skill('one'); two = self.skill('two')
        sources = [{**one,'task':'research','supported_engines':['GPTUI']},
                   {**one,'task':'research','supported_engines':['GROK']},
                   {**one,'task':'drawing','supported_engines':['GPTUI']}, two]
        rows = self.catalog(sources)['packages']
        self.assertEqual(len(rows),4); self.assertEqual(len({r['id'] for r in rows}),4)
        self.assertEqual({r['name'] for r in rows},{'Same name'})

    def test_identical_physical_source_keeps_both_declared_urls_without_merging_foreign_package(self):
        one = self.skill('one'); two = self.skill('two')
        result = self.catalog([{**one,'origin_urls':['https://example.test/one']},
            {**one,'origin_urls':['https://example.test/two']},
            {**two,'origin_urls':['https://example.test/one']}])
        self.assertEqual(len(result['packages']),2)
        row = next(r for r in result['packages'] if r['root']==str(self.project/'one'))
        self.assertEqual({r['value'] for r in row['origins'] if r['kind']=='DECLARED_URL'},
                         {'https://example.test/one','https://example.test/two'})

    def test_source_controlled_course_example_cli_sdk_types_and_management(self):
        self.project.joinpath('declarations').mkdir()
        sources = [{'path':str(self.project/'declarations'),'format':'declared','name':name,
                    'task':name,'version':'declared-1','artifact_kind':artifact,'content_kind':content,
                    'management':'UPSTREAM_MANAGED'}
                   for name,artifact,content in [('cli','CLI','EXAMPLE'),('sdk','SDK','COURSE')]]
        rows = self.catalog(sources)['packages']
        self.assertEqual({r['artifact_kind'] for r in rows},{'CLI','SDK'})
        self.assertEqual({r['content_kind'] for r in rows},{'COURSE','EXAMPLE'})
        for row in rows:
            self.assertEqual(row['stages']['artifact']['status'],'DECLARATION_ONLY')
            self.assertEqual(row['stages']['installation']['status'],'UNKNOWN')
            self.assertEqual(row['management'],'UPSTREAM_MANAGED')
            self.assertIsNone(row['manifest'])

    def test_untrusted_ready_evidence_never_changes_lifecycle(self):
        item = {**self.skill(), 'loaded':True, 'integration':'READY'}
        result = self.catalog([item], evidence=['Caller says READY'])
        self.assertEqual(result['context']['evidence']['status'],'NOT_VERIFIED')
        self.assertEqual(result['packages'][0]['stages']['loading']['status'],'UNKNOWN')
        self.assertEqual(result['packages'][0]['stages']['integration']['status'],'UNKNOWN')

    def test_raw_bom_crlf_binding_and_stale_reference_rebind(self):
        raw = b'\xef\xbb\xbf---\r\nname: Owned\r\nversion: "1"\r\n---\r\nOwned\r\n'
        path = self.write('bom/SKILL.md',raw)
        source = {'path':str(path.parent),'format':'skill'}
        context = {**self.context,'sources':[source]}
        row = self.catalog([source])['packages'][0]
        self.assertEqual(row['manifest']['source_sha256'],hashlib.sha256(raw).hexdigest())
        self.assertEqual(row['manifest']['bytes'],len(raw))
        reference = {'id':row['id'],'source_revision':row['source_revision']}
        self.assertEqual(self.registry.package_reference(reference,context)['status'],'FOUND')
        path.write_bytes(raw.replace(b'"1"',b'"2"'))
        changed = self.registry.package_reference(reference,context)
        self.assertEqual(changed['status'],'STALE'); self.assertIsNone(changed['package'])
        fresh = self.registry.package_reference(row['id'],context)
        self.assertEqual(fresh['package']['version']['declared'],'2')
        self.assertNotEqual(changed['reference']['source_revision'],reference['source_revision'])

    def test_reference_rejects_caller_root_and_unknown_locator(self):
        row = self.catalog([self.skill()])['packages'][0]
        with self.assertRaisesRegex(ValueError,'PACKAGE_REFERENCE_INVALID'):
            self.registry.package_reference({'id':row['id'],'root':str(self.project)},self.context)
        unknown = self.registry.package_reference('package-'+'0'*24,self.context)
        self.assertEqual(unknown['status'],'NOT_FOUND')
        self.assertIsNone(unknown['package'])

    def test_private_paths_traversal_network_and_symlinks_are_never_read(self):
        from backend import platform_files
        item = self.skill(resources=['auth.json','../outside.txt','.env','config.toml'])
        self.write('package/auth.json','OWNED_PRIVATE_SENTINEL')
        calls = []; original = platform_files.secure_open
        def secured(path,flags,*args,**kwargs):
            calls.append(str(path))
            self.assertFalse(flags & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC))
            return original(path,flags,*args,**kwargs)
        with patch.object(platform_files,'secure_open',side_effect=secured):
            row = self.catalog([item])['packages'][0]
            self.assertTrue(all(r['status']=='BLOCKED' for r in row['declared_resources']))
            reader = self.registry._PackageReader(Path(item['path']))
            with self.assertRaises(ValueError): reader.read('auth.json')
        self.assertEqual([Path(p).name for p in calls],['SKILL.md'])
        for root in ('https://example.test/package','../relative','//server/share'):
            result = self.catalog([{'path':root,'format':'skill'}])
            self.assertEqual(result['packages'],[])
            self.assertTrue(result['omissions'])

    def test_discovery_cannot_import_packages_start_processes_network_or_write(self):
        import builtins
        from backend import platform_files
        item = self.skill(); self.write('package/run.py','raise AssertionError("EXECUTED")')
        original_import = builtins.__import__; original_open = platform_files.secure_open
        def importing(name,*args,**kwargs):
            if name.startswith(('owned_package','backend.flow_providers','backend.research_workbench')):
                raise AssertionError('PACKAGE_OR_ADAPTER_IMPORT')
            return original_import(name,*args,**kwargs)
        def opening(path,flags,*args,**kwargs):
            self.assertFalse(flags & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC))
            return original_open(path,flags,*args,**kwargs)
        with patch.object(builtins,'__import__',side_effect=importing),\
             patch.object(platform_files,'secure_open',side_effect=opening),\
             patch.object(subprocess,'Popen',side_effect=AssertionError('PROCESS_START')),\
             patch.object(socket,'socket',side_effect=AssertionError('NETWORK_START')),\
             patch.object(Path,'write_bytes',side_effect=AssertionError('WRITE')),\
             patch.object(Path,'write_text',side_effect=AssertionError('WRITE')):
            result = self.catalog([item])
        self.assertEqual(len(result['packages']),1)

    def test_file_source_directory_and_shared_read_budgets_are_explicit(self):
        item = self.skill()
        self.write('huge/SKILL.md',b'x'*(self.registry._PACKAGE_MAX_FILE+1))
        result = self.catalog([item,{'path':str(self.project/'huge'),'format':'skill'}])
        self.assertEqual(len(result['packages']),1); self.assertTrue(result['omissions'])
        with patch.object(self.registry,'_PACKAGE_MAX_FILES',1):
            result = self.catalog([item,self.skill('two')])
            self.assertEqual(len(result['packages']),1); self.assertTrue(result['omissions'])
        with self.assertRaisesRegex(ValueError,'PACKAGE_SOURCE_BUDGET'):
            self.catalog([item]*65)
        self.write('skills/a/SKILL.md','Owned'); self.write('skills/b/SKILL.md','Owned')
        self.write('skills/c/SKILL.md','Owned')
        with patch.object(self.registry,'_PACKAGE_MAX_ENTRIES',2):
            result = self.catalog([],include_bundled=True)
            self.assertIn('BUNDLED_ROOT_UNAVAILABLE',{r['code'] for r in result['omissions']})

    def test_invalid_json_duplicate_fields_and_unsupported_yaml_are_explicit(self):
        self.write('bad/.codex-plugin/plugin.json','{"name":"one","name":"two"}')
        result = self.catalog([{'path':str(self.project/'bad'),'format':'codex-plugin'}])
        self.assertEqual(result['packages'],[]); self.assertTrue(result['omissions'])
        self.write('yaml/SKILL.md','---\nname: Owned\ndescription: >\n  multiline\n---\n')
        row = self.catalog([{'path':str(self.project/'yaml'),'format':'skill'}])['packages'][0]
        self.assertIn('FRONTMATTER_UNSUPPORTED',row['findings'])
        result = self.catalog([{'path':str(self.project),'format':[]},42])
        self.assertEqual(len(result['omissions']),2)

    def test_binary_reader_raw_binding_and_resource_existence_fingerprint(self):
        item = self.skill(resources=['image.bin'])
        context = {**self.context,'sources':[item]}
        row = self.catalog([item])['packages'][0]
        raw = b'\x00\x01owned'; self.write('package/image.bin',raw)
        reader = self.registry._PackageReader(self.project/'package')
        read,ref = reader.read_bytes('image.bin')
        self.assertEqual(read,raw); self.assertEqual(ref['source_sha256'],hashlib.sha256(raw).hexdigest())
        self.assertEqual(self.registry.package_reference({'id':row['id'],
            'source_revision':row['source_revision']},context)['status'],'STALE')

    def test_flow_policy_reads_real_source_without_import_or_ready_claim(self):
        self.write('backend/flow_providers.py',(PROJECT/'backend/flow_providers.py').read_bytes())
        item = self.plugin()
        result = self.catalog([item],engine='FLOW',provider='codex')
        self.assertEqual(result['policy']['status'],'SOURCE_DECLARED')
        self.assertTrue({'apps','plugins','mcp'}<=set(result['policy']['blocked']))
        self.assertEqual(result['packages'][0]['stages']['integration']['status'],'POLICY_BLOCKED')
        self.assertFalse(result['policy']['runtime_verified'])
        with patch.object(self.registry,'_PACKAGE_MAX_FILES',1):
            limited=self.catalog([item],engine='FLOW',provider='codex')
        self.assertEqual(limited['measurement']['files'],1)
        self.assertEqual(limited['policy']['status'],'UNKNOWN')
        self.assertEqual(limited['packages'][0]['stages']['integration']['status'],'UNKNOWN')
        self.write('backend/flow_providers.py','class CodexProvider: pass\n')
        result = self.catalog([item],engine='FLOW',provider='codex')
        self.assertEqual(result['policy']['status'],'UNKNOWN')
        self.assertEqual(result['packages'][0]['stages']['integration']['status'],'UNKNOWN')

    def test_default_source_discovery_and_actual_trusted_aliases(self):
        result = self.registry.package_catalog({'project_root':PROJECT})
        skills = [r for r in result['packages'] if r['format']=='SKILL']
        self.assertEqual(len(skills),5)
        self.assertTrue(all(r['version']['status']=='MISSING' for r in skills))
        self.assertEqual(len({r['id'] for r in skills}),5)
        for row in skills:
            aliases = {o['value'] for o in row['origins'] if o['kind']=='TRUSTED_ALIAS'}
            self.assertTrue(any('.agents' in value for value in aliases))
            self.assertTrue(any('.grok' in value for value in aliases))
        self.assertEqual(set(result['coverage']),{f'{i:02}' for i in range(1,12)})
        self.assertEqual(result['coverage']['10'],'EXPLICIT_SOURCE_BOUND_BASELINE_API')
        self.assertEqual(result['coverage']['11'],'LOCAL_TRANSFER_STATIC_AVAILABILITY')
        MEASUREMENTS.update(default_packages=len(result['packages']),default_skills=len(skills),
                            manifest_reads=result['measurement']['files'],manifest_bytes=result['measurement']['bytes'])

    def test_explicit_canonical_aliases_merge_even_when_bundled_listing_is_disabled(self):
        sources = [{'path':str(PROJECT/root/'visible-web'),'format':'skill'}
                   for root in ('skills','.agents/skills','.grok/skills')]
        result = self.registry.package_catalog({'project_root':PROJECT,'include_bundled':False,
                                               'sources':sources})
        self.assertEqual(len(result['packages']),1)
        self.assertEqual(result['omissions'],[])
        self.assertEqual(result['packages'][0]['root'],str((PROJECT/'skills/visible-web').resolve()))
        origins=result['packages'][0]['origins']
        self.assertEqual(len([o for o in origins if o['kind']=='TRUSTED_ALIAS']),2)

    def test_alias_target_drift_does_not_follow_foreign_content(self):
        alias=PROJECT/'.agents/skills'; original=Path.resolve
        def resolving(path,*args,**kwargs):
            if path==alias:return self.project
            return original(path,*args,**kwargs)
        with patch.object(Path,'resolve',resolving):
            result=self.registry.package_catalog({'project_root':PROJECT,'include_bundled':False})
        self.assertIn('TRUSTED_ALIAS_TARGET_CHANGED',{r['code'] for r in result['omissions']})
        self.assertEqual(result['packages'],[])

    def test_source_changes_during_read_are_rejected_with_specific_reason(self):
        item=self.skill(); path=Path(item['path'])/'SKILL.md'
        original=os.read; changed=[]
        def reading(descriptor,size):
            raw=original(descriptor,size)
            if not changed:
                changed.append(True);path.write_bytes(raw+b'changed')
            return raw
        with patch.object(os,'read',side_effect=reading):
            result=self.catalog([item])
        self.assertEqual(result['packages'],[])
        self.assertIn(result['omissions'][0]['code'],
                      {'PACKAGE_SOURCE_CHANGED','PACKAGE_SOURCE_CHANGED_OR_BUDGET'})
        self.assertEqual(result['measurement']['files'],1)
        self.assertGreater(result['measurement']['bytes'],0)

    def test_bare_generated_filename_does_not_become_required_resource(self):
        item=self.skill()
        path=Path(item['path'])/'SKILL.md'
        path.write_text(path.read_text(encoding='utf-8')+'Generate `job.json` as an output example.\n',encoding='utf-8')
        row=self.catalog([item])['packages'][0]
        self.assertEqual(row['declared_resources'],[])

    def test_invalid_source_roots_are_rejected_before_any_metadata_io(self):
        invalid=['relative-package','../parent-package','//server/share/package',
                 str(self.project/'sub/../escaped'),str(self.project/'nul\0package')]
        invalid_paths={str(Path(value)) for value in invalid}
        original_stat=os.stat;original_lstat=os.lstat;original_resolve=Path.resolve
        touched=[]
        def guarded(call,path,*args,**kwargs):
            if str(path) in invalid_paths:
                touched.append(str(path));raise AssertionError('INVALID_ROOT_METADATA_IO')
            return call(path,*args,**kwargs)
        with patch.object(os,'stat',side_effect=lambda p,*a,**k:guarded(original_stat,p,*a,**k)),\
             patch.object(os,'lstat',side_effect=lambda p,*a,**k:guarded(original_lstat,p,*a,**k)),\
             patch.object(Path,'resolve',lambda p,*a,**k:guarded(original_resolve,p,*a,**k)):
            for path in invalid:
                with self.subTest(path=repr(path)):
                    result=self.catalog([{'path':path,'format':'skill'}])
                    self.assertEqual(result['packages'],[])
                    self.assertTrue(result['omissions'])
        self.assertEqual(touched,[])

    def test_foreign_link_to_canonical_skill_is_not_promoted_to_trusted_alias(self):
        import stat
        foreign=self.project/'foreign/visible-web';foreign.mkdir(parents=True)
        canonical=PROJECT/'skills/visible-web'
        metadata=os.stat(foreign)
        linked=os.stat_result((stat.S_IFLNK|0o777,*tuple(metadata)[1:]))
        original_stat=os.stat;original_link=Path.is_symlink;original_resolve=Path.resolve
        def stating(path,*args,**kwargs):
            if Path(path)==foreign and kwargs.get('follow_symlinks') is False:return linked
            return original_stat(path,*args,**kwargs)
        def resolving(path,*args,**kwargs):
            if path==foreign:return canonical.resolve()
            return original_resolve(path,*args,**kwargs)
        def is_link(path):return True if path==foreign else original_link(path)
        with patch.object(os,'stat',side_effect=stating),patch.object(Path,'is_symlink',is_link),\
             patch.object(Path,'resolve',resolving):
            result=self.registry.package_catalog({'project_root':PROJECT,'include_bundled':False,
                'sources':[{'path':str(foreign),'format':'skill'}]})
        self.assertEqual(result['packages'],[])
        self.assertIn('PACKAGE_REPARSE_REJECTED',{r['code'] for r in result['omissions']})

    def test_declared_cli_and_sdk_share_context_without_collapsing_typed_identity(self):
        folder=self.project/'declarations';folder.mkdir()
        base={'path':str(folder),'format':'declared','name':'Same declared runtime',
              'task':'Same task','provider':'Same provider','supported_engines':['GPTUI'],
              'content_kind':'EXAMPLE','version':'1.0'}
        rows=self.catalog([{**base,'artifact_kind':'CLI'},{**base,'artifact_kind':'SDK'}])['packages']
        self.assertEqual(len(rows),2)
        self.assertEqual({r['artifact_kind'] for r in rows},{'CLI','SDK'})
        self.assertEqual(len({r['id'] for r in rows}),2)
        self.assertEqual({r['task'] for r in rows},{'Same task'})

    def test_bundled_children_and_manifests_reject_reparse_before_following_metadata(self):
        import stat
        original_stat=os.stat
        for folder,manifest_name in [('skills','SKILL.md'),('knowledge/web-gpts','MANIFEST.json')]:
            for link_at in ('child','manifest'):
                with self.subTest(folder=folder,link_at=link_at):
                    project=self.project/(folder.replace('/','-')+'-'+link_at)
                    child=project/folder/'foreign';child.mkdir(parents=True)
                    manifest=child/manifest_name
                    manifest.write_text('---\nname: Owned\n---\n' if manifest_name=='SKILL.md' else '{"package_name":"Owned"}',encoding='utf-8')
                    rejected=child if link_at=='child' else manifest
                    metadata=original_stat(rejected)
                    linked=os.stat_result((stat.S_IFLNK|0o777,*tuple(metadata)[1:]))
                    followed=[]
                    def stating(path,*args,**kwargs):
                        target=Path(path)
                        if target==rejected and kwargs.get('follow_symlinks') is False:
                            return linked
                        if kwargs.get('follow_symlinks',True) and (target==rejected or rejected in target.parents):
                            followed.append(str(target))
                            raise AssertionError('BUNDLED_REPARSE_METADATA_FOLLOWED')
                        return original_stat(path,*args,**kwargs)
                    with patch.object(os,'stat',side_effect=stating):
                        result=self.registry.package_catalog({'project_root':project,'include_bundled':True})
                    self.assertEqual(followed,[])
                    self.assertEqual(result['packages'],[])
                    self.assertIn('PACKAGE_REPARSE_REJECTED',{item['code'] for item in result['omissions']})
                    self.assertEqual(result['measurement']['bytes'],0)


if __name__ == '__main__': unittest.main()
