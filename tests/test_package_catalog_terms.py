"""Real passive import, mounted host reopen, persisted source history and Settings.

All named offers below are owned historical fixtures, not present-day vendor
claims. Socket/process construction is forbidden in the normal product case.
"""
from contextlib import ExitStack
import copy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('QT_QUICK_BACKEND', 'software')
os.environ.setdefault('QML_DISABLE_DISK_CACHE', '1')
from backend import package_catalog_terms as terms
from backend import workbench_registry as registry
from backend import package_transfer as transfer
from backend.test_artifact_budget import ArtifactBudget

NOW = datetime(2026, 12, 2, tzinfo=timezone.utc)
LATER = datetime(2027, 2, 1, tzinfo=timezone.utc)


def source(section='offer', checked='2026-12-01T10:00:00+00:00'):
    return dict(url='https://example.test/owned/' + section, checked_at=checked, valid_until=None)


def offer(identity='fixture-5', provider='Owned historical A', model='Same label', kind='SIGNUP_CREDIT'):
    return dict(id=identity, provider=provider, model=model, modalities=['text', 'image'], plan='Fixture plan',
        source=source(), period=dict(starts_at='2026-11-01T00:00:00+00:00', ends_at='2026-12-20T00:00:00+00:00'),
        price=dict(kind=kind, basis=None, source=source('price', '2026-11-30T09:00:00+00:00')),
        access=dict(requirements=['Paid seat required', 'Admin must enable'], seat_type='Fixture seat',
            admin_enable='Required', api_credits='Separate credits', source=source('access', '2026-11-29T08:00:00+00:00')),
        quota=dict(pool_id='shared-fixture', capacity=100, remaining=40, unit='credits',
            reset_at='2026-12-15T00:00:00+00:00', rollover=False, source=source('quota')),
        subscription=dict(reported_plan='User-reported fixture plan', source=source('subscription')),
        drift=dict(reported_status='FAILED', source=source('drift')))


def document(*offers):
    return dict(schema=terms.SCHEMA, offers=list(offers or [offer()]))


def skill(path, raw):
    path.write_text('---\nname: Owned historical offers\nversion: "1"\ncatalog_terms: '
        + json.dumps(raw, ensure_ascii=False) + '\n---\nOwned fixture instructions.\n', encoding='utf-8')


class CatalogTermsTests(unittest.TestCase):
    def setUp(self):
        self.resources = ExitStack(); self.addCleanup(self.resources.close)
        temporary = self.resources.enter_context(tempfile.TemporaryDirectory(prefix='gg-offer-case-'))
        self.budget = self.resources.enter_context(ArtifactBudget(Path(temporary)))
        self.project = self.budget.path / 'project'; self.project.mkdir()
        self.package = self.project / 'owned'; self.package.mkdir()
        self.path = self.package / 'SKILL.md'
        self.context = dict(project_root=str(self.project), include_bundled=False,
            sources=[dict(path=str(self.package), format='skill', provider='native declaration')])
        self.resources.enter_context(patch.object(socket, 'socket', side_effect=AssertionError('NO_NETWORK')))
        self.resources.enter_context(patch.object(subprocess, 'Popen', side_effect=AssertionError('NO_PROCESS')))

    def tearDown(self):
        self.budget.check_budget()

    def test_expired_promo_preserves_all_original_conditions_and_never_appears_current_free(self):
        raw = document(offer(), offer('fixture-51', kind='RECURRING_FREE_TIER'), offer('fixture-52', kind='PAID'))
        before = copy.deepcopy(raw)
        recent = terms.terms_view(raw, now=NOW)
        expired = terms.terms_view(raw, now=LATER)
        self.assertEqual(raw, before)
        self.assertEqual({o['price']['kind'] for o in expired['offers']}, {'SIGNUP_CREDIT', 'RECURRING_FREE_TIER', 'PAID'})
        for o in expired['offers']:
            self.assertEqual(o['state'], 'HISTORICAL')
            self.assertEqual(o['current_price_kind'], 'UNKNOWN')
            self.assertEqual(o['access'], raw['offers'][0]['access'])
            self.assertEqual(o['verification']['account_access'], 'UNKNOWN')
            self.assertIsNone(o['usable_quota'])
        self.assertEqual(recent['quota_pools'][0]['declared_remaining'], 40)
        self.assertIsNone(expired['quota_pools'][0]['declared_remaining'])
        self.assertIsNone(recent['quota_pools'][0]['usable_remaining'])

    def test_each_section_has_own_age_and_future_or_expired_source_is_not_current(self):
        raw = document()
        raw['offers'][0]['price']['source'] = source('older-price', '2026-09-01T00:00:00+00:00')
        view = terms.terms_view(raw, now=NOW)['offers'][0]
        self.assertEqual(view['source_ages']['price'], 'HISTORICAL')
        self.assertEqual(view['source_ages']['access'], 'RECENT_DECLARATION')
        self.assertEqual(view['state'], 'HISTORICAL')
        raw['offers'][0]['source']['checked_at'] = '2027-01-01T00:00:00+00:00'
        self.assertEqual(terms.terms_view(raw, now=NOW)['offers'][0]['source_ages']['offer'], 'FUTURE_UNVERIFIED')
        raw = document(); raw['offers'][0]['source']['valid_until'] = '2026-12-02T00:00:00+00:00'
        self.assertEqual(terms.terms_view(raw, now=NOW)['offers'][0]['state'], 'HISTORICAL')

    def test_pool_is_shared_across_models_and_packages_but_same_model_other_provider_is_separate(self):
        a = offer(); b = offer('second-model', model='Other label')
        c = offer('other-provider', provider='Owned historical B', kind='PAID')
        skill(self.path, document(a, b))
        other = self.project / 'two'; other.mkdir(); skill(other / 'SKILL.md', document(c))
        third = self.project / 'three'; third.mkdir(); skill(third / 'SKILL.md', document(offer('third-row')))
        context = dict(self.context, sources=[*self.context['sources'],
            dict(path=str(other), format='skill'), dict(path=str(third), format='skill')])
        actual = terms.terms_view
        with patch.object(terms, 'terms_view', side_effect=lambda value: actual(value, now=NOW)):
            catalog = registry.package_catalog(context)
        pools = catalog['catalog_terms_quota_pools']
        self.assertEqual(len(pools), 2)
        shared = next(p for p in pools if p['provider'] == a['provider'])
        self.assertEqual(len(shared['offers']), 3)
        self.assertEqual(shared['declared_remaining'], 40)
        self.assertIsNone(shared['usable_remaining'])
        self.assertTrue(shared['counted_once'])
        b['quota']['remaining'] = 1
        conflict = terms.terms_view(document(a, b), now=NOW)['quota_pools'][0]
        self.assertIsNone(conflict['declared_remaining'])

    def test_aging_does_not_change_revision_and_source_or_price_changes_do(self):
        raw = document(); skill(self.path, raw)
        actual = terms.terms_view
        with patch.object(terms, 'terms_view', side_effect=lambda value: actual(value, now=NOW)):
            first = registry.package_catalog(self.context)['packages'][0]
        with patch.object(terms, 'terms_view', side_effect=lambda value: actual(value, now=LATER)):
            old = registry.package_catalog(self.context)['packages'][0]
        self.assertEqual(first['source_revision'], old['source_revision'])
        self.assertEqual(old['catalog_terms'], raw)
        raw['offers'][0]['price']['basis'] = 'Fixture credits per request'
        skill(self.path, raw)
        changed = registry.package_catalog(self.context)['packages'][0]
        self.assertNotEqual(first['source_revision'], changed['source_revision'])
        from backend.research_workbench import package_preflight
        with self.assertRaisesRegex(ValueError, 'PACKAGE_SOURCE_CHANGED'):
            package_preflight({k:first[k] for k in ('id', 'source_revision')}, self.context)

    def test_untrusted_manifest_and_transport_cannot_mint_verification_or_authority(self):
        for field in ('account_access', 'runtime_verified', 'action_authority'):
            with self.subTest(field=field):
                raw = document(); raw['offers'][0][field] = 'VERIFIED'
                skill(self.path, raw)
                row = registry.package_catalog(self.context)['packages'][0]
                self.assertNotIn('catalog_terms', row)
                self.assertIn('CATALOG_TERMS_UNSUPPORTED', row['findings'])
                self.assertEqual(row['action_authority'], 'NONE')
        skill(self.path, document())
        row = registry.package_catalog(self.context)['packages'][0]
        target = self.budget.path / 'export'
        transfer.export_package({k:row[k] for k in ('id', 'source_revision')}, target, self.context)
        p = target / transfer.MANIFEST
        doc = json.loads(p.read_text(encoding='utf-8')); doc['declaration']['catalog_terms']['account_access'] = 'VERIFIED'
        p.write_text(json.dumps(doc), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'PACKAGE_CATALOG_TERMS_INVALID'):
            transfer.inspect_package_import(target)

    def test_invalid_numbers_dates_urls_and_unbounded_fields_stay_inert_unknown(self):
        mutations = [lambda o:o['quota'].update(remaining=True), lambda o:o['quota'].update(remaining=10**400),
            lambda o:o['quota'].update(remaining=float('nan')), lambda o:o['source'].update(checked_at='2026-12-01'),
            lambda o:o['source'].update(url='https://user:password@example.test/private'),
            lambda o:o['price'].update(kind=[]), lambda o:o['access'].update(requirements=['x']*17)]
        for mutate in mutations:
            raw = document(); mutate(raw['offers'][0])
            with self.subTest(mutation=mutate), self.assertRaises(ValueError):
                terms.normalize_terms(raw)

    def test_later_unknown_price_keeps_older_exact_source_basis_age_without_changing_current_or_baselines(self):
        raw = document(offer(kind='PAID'))
        raw['offers'][0]['price'].update(basis='Owned fixture per-request basis',
            source=source('old-price', '2020-01-01T10:00:00+00:00'))
        failed = copy.deepcopy(raw)
        failed['offers'][0]['price'].update(kind='UNKNOWN', basis=None, source=source('unknown-price'))
        failed['offers'][0]['access'].update(requirements=[], seat_type=None, admin_enable=None, api_credits=None)
        records = [dict(reference=dict(id='exact-package', source_revision='a'*64),
            created_at='2026-12-01T10:00:00+00:00', declaration=dict(catalog_terms=raw)),
            dict(reference=dict(id='exact-package', source_revision='b'*64),
                 created_at='2026-12-02T10:00:00+00:00', declaration=dict(catalog_terms=failed))]
        before = copy.deepcopy(records)
        row = dict(id='exact-package', catalog_terms=failed, catalog_terms_view=terms.terms_view(failed, now=NOW))
        terms.attach_terms_history([row], records)
        history = row['catalog_terms_history']
        basis = next(p for p in history['preserved_price'] if p['field'] == 'basis')
        kind = next(p for p in history['preserved_price'] if p['field'] == 'kind')
        self.assertEqual(basis['value'], 'Owned fixture per-request basis')
        self.assertEqual(basis['source'], raw['offers'][0]['price']['source'])
        self.assertEqual(basis['reference'], records[0]['reference'])
        self.assertEqual(basis['source_age'], 'HISTORICAL')
        self.assertGreaterEqual(basis['source_age_days'], 30)
        self.assertEqual(kind['value'], 'PAID')
        self.assertEqual(history['view']['offers'][0]['price']['kind'], 'UNKNOWN')
        self.assertIsNone(history['view']['offers'][0]['price']['basis'])
        self.assertEqual(row['catalog_terms_view']['account_access'], 'UNKNOWN')
        self.assertIsNone(row['catalog_terms_view']['usable_quota'])
        self.assertEqual(records, before)
        # A same-label offer with another plan is not a historical price source.
        other = copy.deepcopy(records)
        other[0]['declaration']['catalog_terms']['offers'][0]['plan'] = 'Different plan'
        terms.attach_terms_history([row], other)
        self.assertEqual(row['catalog_terms_history']['preserved_price'], [])


from tests import test_package_transfer_host as host_fixture


class CatalogTermsHostTests(unittest.TestCase):
    setUpClass = classmethod(host_fixture.HostTransferTests.setUpClass.__func__)
    setUp = host_fixture.HostTransferTests.setUp
    tearDown = host_fixture.HostTransferTests.tearDown
    new_host = host_fixture.HostTransferTests.new_host
    wait = host_fixture.HostTransferTests.wait
    ref = host_fixture.HostTransferTests.ref
    operation = host_fixture.HostTransferTests.operation
    export = host_fixture.HostTransferTests.export

    def test_public_host_import_snapshot_fresh_reopen_and_failed_current_read_keep_saved_access(self):
        from PySide6.QtCore import QObject
        from backend.desktop_settings import save_settings, load_settings
        raw = document(offer(kind='PAID'))
        raw['offers'][0]['price'].update(basis='Owned fixture per-request basis',
            source=source('old-price', '2020-01-01T10:00:00+00:00'))
        skill(self.package / 'SKILL.md', raw)
        with patch.object(socket, 'socket', side_effect=AssertionError('NO_NETWORK')), \
             patch.object(subprocess, 'Popen', side_effect=AssertionError('NO_PROCESS')):
            self.export()
            review = self.operation(lambda:self.host.inspectWorkbenchPackageImport(str(self.destination)), 'import-review')
            self.assertEqual(review['declaration']['catalog_terms'], raw)
            imported = self.operation(lambda:self.host.importWorkbenchPackage(str(self.destination),
                str(self.imported), review['review_revision']), 'import')
            self.assertEqual(imported['status'], 'IMPORTED')
            self.assertEqual(imported['package']['catalog_terms'], raw)
            self.root.setProperty('dataVaultFolders', [str(self.imported)])
            before = len(self.publications)
            self.host.loadWorkbenchPackages(); self.wait(lambda:len(self.publications) > before)
            row = next(r for r in self.publications[-1]['packages'] if r['root'] == str(self.imported / 'content'))
            ref = {k:row[k] for k in ('id', 'source_revision')}
            saved = self.operation(lambda:self.host.snapshotWorkbenchPackage(json.dumps(ref)), 'snapshot')
            self.assertEqual(saved['baseline']['declaration']['catalog_terms'], raw)
            settings = self.budget.path / 'settings.json'
            save_settings({'dataVaultFolders':[str(self.imported)]}, settings)
            # A failed later observation supplies no access requirements. It
            # cannot overwrite the independently persisted last source bytes.
            failed = copy.deepcopy(raw)
            failed['offers'][0]['access'].update(requirements=[], seat_type=None, admin_enable=None, api_credits=None)
            failed['offers'][0]['price'].update(kind='UNKNOWN', basis=None, source=source('unknown-price'))
            skill(self.imported / 'content/SKILL.md', failed)
            root = QObject(); root.setProperty('engineTarget', 'GPT_TUI')
            root.setProperty('dataVaultFolders', load_settings(settings)['dataVaultFolders'])
            fresh = self.new_host(root)
            before = len(self.publications)
            fresh.loadWorkbenchPackages(); self.wait(lambda:len(self.publications) > before)
            current = next(r for r in self.publications[-1]['packages'] if r['id'] == row['id'])
            history = current['catalog_terms_history']
            self.assertEqual(history['view']['offers'][0]['access']['requirements'], ['Paid seat required', 'Admin must enable'])
            self.assertEqual(history['evidence_scope'], 'SAVED_LOCAL_SOURCE_BYTES_NOT_ACCOUNT_VERIFICATION')
            self.assertEqual(history['view']['account_access'], 'UNKNOWN')
            self.assertFalse(history['view']['runtime_verified'])
            self.assertEqual(history['reference'], ref)
            self.assertNotEqual(current['source_revision'], ref['source_revision'])
            self.assertIsNone(current['catalog_terms_view']['usable_quota'])
            current_ref = {k:current[k] for k in ('id', 'source_revision')}
            self.operation(lambda:fresh.snapshotWorkbenchPackage(json.dumps(current_ref)), 'snapshot')
            before = len(self.publications)
            fresh.loadWorkbenchPackages(); self.wait(lambda:len(self.publications) > before)
            after = next(r for r in self.publications[-1]['packages'] if r['id'] == row['id'])
            self.assertEqual(after['catalog_terms_history']['view']['offers'][0]['access']['requirements'], [])
            preserved = after['catalog_terms_history']['preserved_access']
            requirement = next(a for a in preserved if a['field'] == 'requirements')
            self.assertEqual(requirement['value'], ['Paid seat required', 'Admin must enable'])
            self.assertEqual(requirement['reference'], ref)
            price = next(p for p in after['catalog_terms_history']['preserved_price'] if p['field'] == 'basis')
            self.assertEqual(price['value'], 'Owned fixture per-request basis')
            self.assertEqual(price['source']['url'], 'https://example.test/owned/old-price')
            self.assertEqual(price['source_age'], 'HISTORICAL')
            self.assertEqual(price['reference'], ref)
            self.assertEqual(after['catalog_terms_history']['view']['offers'][0]['price']['kind'], 'UNKNOWN')
            self.assertIsNone(after['catalog_terms_history']['view']['offers'][0]['price']['basis'])
            # Persistent source snapshots survive a failed stale preflight.
            result = self.operation(lambda:fresh.preflightWorkbenchPackage(json.dumps(ref)), 'preflight')
            self.assertEqual(result['error'], 'PACKAGE_SOURCE_CHANGED')
            self.assertTrue(any(b['declaration']['catalog_terms'] == raw for b in registry.package_baselines()['baselines']))


from tests import test_package_settings as settings_fixture


class CatalogTermsUiTests(unittest.TestCase):
    setUpClass = classmethod(settings_fixture.PackagesUiTests.setUpClass.__func__)
    setUp = settings_fixture.PackagesUiTests.setUp
    tearDown = settings_fixture.PackagesUiTests.tearDown
    package = settings_fixture.PackagesUiTests.package
    open = settings_fixture.PackagesUiTests.open
    js = settings_fixture.PackagesUiTests.js
    children = settings_fixture.PackagesUiTests.children
    visual_items = settings_fixture.PackagesUiTests.visual_items
    click = settings_fixture.PackagesUiTests.click

    def test_real_settings_chain_shows_historical_terms_own_sources_unknowns_and_retained_access(self):
        from PySide6.QtCore import QObject, QPoint, QPointF
        from PySide6.QtTest import QTest
        raw = document(offer(), offer('same-label-other-provider', provider='Owned historical B', kind='PAID'))
        row = self.packages[0]
        row.update(catalog_terms=raw, catalog_terms_view=terms.terms_view(raw, now=LATER))
        self.window.setProperty('packagesJson', json.dumps(self.packages)); self.open()
        tooltip = self.js('packageTooltip(packageRows()[0])')
        for text in ('HISTORISKT', 'signupcredit', 'betalmodell', 'Paid seat required', 'Separate credits',
                     'Owned historical A / Same label', 'Owned historical B / Same label', 'prisgrund okänd',
                     '2026-11-30T09:00:00+00:00', '2026-11-29T08:00:00+00:00',
                     'användbar kvot okänd', 'faktiskt konto: okänt', 'Rapporterad drift: FAILED'):
            self.assertIn(text, tooltip)
        self.assertIn('Historiska erbjudanden', self.js('packageSummary(packageRows()[0])'))
        self.js('searchText="Separate credits"')
        self.assertEqual(len(self.js('filteredRows()')), 1)
        self.js('searchText=""')
        self.app.processEvents()
        visual = self.children('settingsPackageRow')[0]
        point = visual.mapToScene(QPointF(15, visual.height()/2))
        QTest.mouseMove(self.window, QPoint(round(point.x()), round(point.y()))); QTest.qWait(550)
        tip = visual.findChild(QObject, 'settingsPackageTooltip')
        self.assertIsNotNone(tip)
        self.assertTrue(tip.property('visible'))
        self.assertIn('Historiska erbjudanden', tip.property('text'))
        self.assertEqual(self.js('Number(contentItem.textFormat)', tip), 0)
        buttons = [b for b in self.children('settingsPackagePreflightButton') if b.property('text') == 'VILLKOR']
        self.assertEqual(len(buttons), 1)
        self.click(buttons[0])
        self.app.processEvents()
        dialog = self.window.findChild(QObject, 'settingsCatalogTermsDialog')
        text = self.window.findChild(QObject, 'settingsCatalogTermsText')
        self.assertTrue(dialog.property('visible'), {'preflight':self.preflight.count(),
            'button_enabled':buttons[0].property('enabled'), 'terms_length':len(self.module.property('termsDetailsText')),
            'warnings':self.warnings})
        self.assertTrue(text.property('readOnly'))
        self.assertEqual(self.js('Number(textFormat)', text), 0)
        self.assertIn('Paid seat required', text.property('text'))
        self.assertLessEqual(dialog.property('height'), self.window.height())
        self.assertGreater(text.property('contentHeight'), 0)
        self.assertEqual(self.preflight.count(), 1)
        self.js('close()', dialog)
        row.pop('catalog_terms_view'); row.pop('catalog_terms')
        raw['offers'][0]['price'].update(kind='PAID', basis='Owned fixture per-request basis',
            source=source('old-price', '2020-01-01T10:00:00+00:00'))
        failed = copy.deepcopy(raw)
        for o in failed['offers']:
            o['access'].update(requirements=[], seat_type=None, admin_enable=None, api_credits=None)
            o['price'].update(kind='UNKNOWN', basis=None, source=source('unknown-price'))
        terms.attach_terms_history([row], [dict(reference=dict(id=row['id'], source_revision='a'*64),
            created_at='2026-12-02T10:00:00+00:00', declaration=dict(catalog_terms=raw)),
            dict(reference=dict(id=row['id'], source_revision='b'*64), created_at='2026-12-03T10:00:00+00:00',
                 declaration=dict(catalog_terms=failed))])
        self.window.setProperty('packagesJson', json.dumps(self.packages)); self.app.processEvents()
        self.assertIn('Sparade källvillkor', self.js('packageSummary(packageRows()[0])'))
        self.assertIn('Paid seat required', self.js('packageTooltip(packageRows()[0])'))
        self.assertIn('Senast sparat känt åtkomstfält', self.js('packageTooltip(packageRows()[0])'))
        saved_text = self.js('packageTooltip(packageRows()[0])')
        for expected in ('Senast sparat känt prisfält', 'Owned fixture per-request basis',
                         'https://example.test/owned/old-price', 'HISTORISKT källunderlag',
                         '2020-01-01T10:00:00+00:00', 'aktuell prisgrund och kontotillgång inte verifierade'):
            self.assertIn(expected, saved_text)
        buttons = [b for b in self.children('settingsPackagePreflightButton') if b.property('text') == 'VILLKOR']
        self.click(buttons[0]); self.app.processEvents()
        self.assertTrue(dialog.property('visible'))
        self.assertIn('Owned fixture per-request basis', text.property('text'))
        self.assertIn('https://example.test/owned/old-price', text.property('text'))
        self.assertIn('HISTORISKT källunderlag', text.property('text'))
        self.assertIn('dagar gammal', text.property('text'))
        self.assertFalse(self.warnings, self.warnings)


if __name__ == '__main__':
    unittest.main()
