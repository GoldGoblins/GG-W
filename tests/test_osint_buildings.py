"""Frozen local footprint formats and the normal public host/QML path."""
from copy import deepcopy
from concurrent.futures import Future
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from backend import osint_buildings as b
from backend.osint_host import OsintHost
from backend.test_artifact_budget import ArtifactBudget

ROOT = Path(__file__).resolve().parents[1]
NOW = '2026-12-02T12:00:00Z'
RING = [[18,59],[18.01,59],[18.01,59.01],[18,59.01],[18,59]]


def package(version='v1', geometry=None, confidence=.8):
    return dict(schema=b.SCHEMA, dataset=dict(id='fixture-dataset', version=version, country='SE', coverage='OWN_FROZEN_TILE_NOT_GOOGLE_COVERAGE',
                source='local:own-source', valid_from='2026-01-01T00:00:00Z', valid_to='2027-01-01T00:00:00Z', quality_gaps=['Synthetic geometry; no external coverage assertion']),
                select_for_map=dict(version=version, at=NOW), confidence_threshold=.7,
                tiles=[dict(id='tile-a', region='own-region-a', bounds=[17,58,19,60], source='local:tile-a', revision='r1', status='READ_DATA', read_at='2026-12-01T00:00:00Z',
                            features=[dict(id='object-1', geometry=geometry or dict(type='Polygon',coordinates=[deepcopy(RING)]), confidence=confidence)])])


class BuildingTests(unittest.TestCase):
    def setUp(self):
        self.budget = ArtifactBudget(Path(tempfile.gettempdir()))
        self.budget.__enter__()
        self.addCleanup(self.budget.__exit__, None, None, None)
        self.catalog = b.BuildingCatalog()

    def test_missing_empty_data_and_confidence_have_distinct_meanings(self):
        p = package(confidence=.2)
        for tid, status in [('empty','READ_EMPTY'),('unknown','MISSING')]:
            tile = deepcopy(p['tiles'][0]); tile.update(id=tid,status=status,features=[],read_at=None if status=='MISSING' else NOW)
            p['tiles'].append(tile)
        value = self.catalog.import_tiles(p)
        self.assertEqual({t['status'] for t in value['tiles']},{'READ_DATA','READ_EMPTY','MISSING'})
        self.assertEqual(value['objects'][0]['status'],'FILTERED_CONFIDENCE')
        self.assertEqual(value['geojson']['features'],[])
        self.assertEqual(next(t for t in value['tiles'] if t['tile_id']=='tile-a')['raw_count'],1)

    def test_dedup_keeps_every_contribution_and_stable_export(self):
        p = package(); other = deepcopy(p['tiles'][0]); other.update(id='tile-b',source='local:tile-b',revision='r2')
        ring=other['features'][0]['geometry']['coordinates'][0]
        other['features'][0]['geometry']['coordinates'][0]=list(reversed(ring))
        p['tiles'].append(other)
        a = self.catalog.import_tiles(p)
        second=b.BuildingCatalog(); p['tiles'].reverse(); c=second.import_tiles(p)
        self.assertEqual(len(a['geojson']['features']),1)
        self.assertEqual(len(a['objects'][0]['contributions']),2)
        self.assertEqual(a['export_sha256'],c['export_sha256'])
        self.assertEqual(a['geojson'],c['geojson'])
        self.assertEqual(a['geojson']['selection']['fixture-dataset']['version'],'v1')

    def test_same_version_conflict_has_no_silent_winner(self):
        p=package(); other=deepcopy(p['tiles'][0]); other['id']='tile-b'; other['features'][0]['geometry']['coordinates'][0][1][0]=18.005; p['tiles'].append(other)
        value=self.catalog.import_tiles(p)
        self.assertTrue(value['objects'][0]['geometry_conflict'])
        self.assertEqual(len(value['objects'][0]['variants']),2)
        self.assertEqual(value['geojson']['features'],[])

    def test_same_tile_exact_revision_retains_competing_geometries_and_reimport_is_idempotent(self):
        first=self.catalog.import_tiles(package())
        p=package();p['tiles'][0]['features'][0]['geometry']['coordinates'][0][1][0]=18.005
        second=self.catalog.import_tiles(p);obj=second['objects'][0]
        self.assertEqual(obj['status'],'GEOMETRY_CONFLICT')
        self.assertEqual(len(obj['contributions']),2)
        self.assertEqual(len(obj['variants']),2)
        self.assertIn(first['objects'][0]['geometry'],[v['geometry'] for v in obj['variants']])
        self.assertEqual({(c['tile_id'],c['source'],c['revision']) for c in obj['contributions']},
                         {('tile-a','local:tile-a','r1')})
        self.assertEqual(second['geojson']['features'],[])
        frozen=deepcopy(self.catalog.tiles)
        history=self.catalog.snapshot(NOW)['objects'][0]['versions']
        self.catalog.import_tiles(p);self.catalog.import_tiles(package())
        self.assertEqual(self.catalog.tiles,frozen)
        self.assertEqual(self.catalog.snapshot(NOW)['objects'][0]['versions'],history)
        self.assertEqual(self.catalog.snapshot()['export_sha256'],second['export_sha256'])

    def test_same_tile_other_sources_and_revisions_keep_all_contributions_in_stable_order(self):
        packages=[package() for _ in range(3)]
        packages[1]['tiles'][0]['source']='local:independent'
        packages[2]['tiles'][0]['revision']='r2'
        other=b.BuildingCatalog()
        for p in packages:self.catalog.import_tiles(p)
        for p in reversed(packages):other.import_tiles(p)
        value=self.catalog.snapshot(NOW);obj=value['objects'][0]
        self.assertEqual(len(value['tiles']),3)
        self.assertEqual(len(obj['contributions']),3)
        self.assertFalse(obj['geometry_conflict'])
        self.assertEqual(len(value['geojson']['features']),1)
        self.assertEqual(value['geojson'],other.snapshot(NOW)['geojson'])
        def provenance(c):return c['tile_id'],c['source'],c['revision'],c['read_at']
        self.assertEqual({provenance(c) for c in obj['contributions']},
                         {('tile-a',p['tiles'][0]['source'],p['tiles'][0]['revision'],'2026-12-01T00:00:00.000000Z') for p in packages})
        conflict=deepcopy(packages[2]);conflict['tiles'][0]['features'][0]['geometry']['coordinates'][0][1][0]=18.005
        changed=self.catalog.import_tiles(conflict)['objects'][0]
        self.assertEqual(changed['status'],'GEOMETRY_CONFLICT')
        self.assertEqual(len(changed['contributions']),4)
        self.assertEqual(len(changed['variants']),2)

    def test_dataset_version_metadata_is_immutable_before_all_existing_tile_keys_are_reimported(self):
        original=package();second=deepcopy(original['tiles'][0]);second['id']='tile-b';original['tiles'].append(second)
        self.catalog.import_tiles(original)
        frozen=deepcopy(self.catalog.tiles);selection=deepcopy(self.catalog.selection);filters=deepcopy(self.catalog.confidence_filters)
        export=self.catalog.snapshot(NOW)['geojson']
        changes={'source':'local:different','country':'OTHER','coverage':'DIFFERENT_DECLARATION',
                 'quality_gaps':['Another declared limitation'],'valid_from':'2026-02-01T00:00:00Z',
                 'valid_to':'2028-01-01T00:00:00Z'}
        for field,value in changes.items():
            with self.subTest(field=field):
                attempt=deepcopy(original);attempt['dataset'][field]=value
                attempt['confidence_threshold']=.99
                attempt['select_for_map']['at']='2026-11-01T00:00:00Z'
                with self.assertRaisesRegex(ValueError,'^DATASET_VERSION_METADATA_CONFLICT$'):
                    self.catalog.import_tiles(attempt)
                self.assertEqual(self.catalog.tiles,frozen)
                self.assertEqual(self.catalog.selection,selection)
                self.assertEqual(self.catalog.confidence_filters,filters)
                self.assertEqual(self.catalog.snapshot(NOW)['geojson'],export)
        invalid=deepcopy(original);invalid['dataset']['valid_to']='2025-01-01T00:00:00Z'
        with self.assertRaisesRegex(ValueError,'^VALIDITY_INTERVAL$'):self.catalog.import_tiles(invalid)
        self.assertEqual(self.catalog.tiles,frozen)

    def test_explicit_new_version_keeps_prior_metadata_and_its_own_confidence_filter(self):
        first=self.catalog.import_tiles(package())
        newer=package('v2');newer['dataset'].update(source='local:new-source',country='OTHER',coverage='NEW_DECLARED_AREA',
            quality_gaps=['New limitation'],valid_from='2026-02-01T00:00:00Z',valid_to='2028-01-01T00:00:00Z')
        newer['confidence_threshold']=.9
        second=self.catalog.import_tiles(newer)
        self.assertEqual(first['objects'][0]['id'],second['objects'][0]['id'])
        self.assertEqual(len(second['objects'][0]['versions']),2)
        self.assertEqual(second['objects'][0]['status'],'FILTERED_CONFIDENCE')
        self.assertEqual(next(t['dataset'] for t in second['tiles'] if t['dataset']['version']=='v1'),first['tiles'][0]['dataset'])
        old=self.catalog.command(dict(op='SELECT',dataset_id='fixture-dataset',version='v1',at=NOW))
        self.assertEqual(old['geojson'],first['geojson'])
        self.assertEqual(old['geojson']['selection']['fixture-dataset']['confidence_threshold'],.7)
        new=self.catalog.command(dict(op='SELECT',dataset_id='fixture-dataset',version='v2',at=NOW))
        self.assertEqual(new['geojson']['features'],[])
        self.assertEqual(new['geojson']['selection']['fixture-dataset']['confidence_threshold'],.9)

    def test_changed_threshold_filters_every_retained_contribution_without_refreshing_source_evidence(self):
        original=package();other=deepcopy(original['tiles'][0]);other.update(id='tile-b',source='local:tile-b',revision='r2')
        other['features'][0]['confidence']=.85;original['tiles'].append(other)
        self.catalog.import_tiles(original);frozen=deepcopy(self.catalog.tiles)
        for threshold,expected in ((.9,'FILTERED_CONFIDENCE'),(.82,'INCLUDED'),(.75,'INCLUDED'),(None,'INCLUDED')):
            with self.subTest(threshold=threshold):
                p=package();p['confidence_threshold']=threshold
                value=self.catalog.import_tiles(p);obj=value['objects'][0]
                self.assertEqual(obj['status'],expected)
                self.assertEqual(len(value['tiles']),2)
                self.assertEqual(self.catalog.tiles,frozen)
                self.assertEqual(value['geojson']['selection']['fixture-dataset']['confidence_threshold'],threshold)
                self.assertEqual({c['confidence_threshold'] for c in obj['contributions']},{threshold})
                self.assertTrue(all(c['passes_threshold']==(threshold is None or c['confidence']>=threshold) for c in obj['contributions']))
                self.assertEqual(len(value['geojson']['features']),int(expected=='INCLUDED'))
        self.catalog.command(dict(op='CLEAR'))
        self.assertEqual(self.catalog.confidence_filters,{})
        self.assertEqual(self.catalog.snapshot()['status'],'MISSING')
        unknown=package(confidence=None)
        self.assertEqual(self.catalog.import_tiles(unknown)['objects'][0]['status'],'FILTERED_CONFIDENCE')
        unknown['confidence_threshold']=None
        unfiltered=self.catalog.import_tiles(unknown)
        self.assertEqual(unfiltered['objects'][0]['status'],'INCLUDED')
        self.assertEqual(len(unfiltered['tiles']),1)

    def test_later_empty_and_missing_tile_observations_do_not_refresh_older_geometry(self):
        self.catalog.import_tiles(package())
        for status in ('READ_EMPTY','MISSING'):
            p=package();p['tiles'][0].update(status=status,features=[],read_at=NOW if status=='READ_EMPTY' else None)
            self.catalog.import_tiles(p)
        value=self.catalog.snapshot(NOW);obj=value['objects'][0]
        self.assertEqual({t['status'] for t in value['tiles']},{'READ_DATA','READ_EMPTY','MISSING'})
        self.assertEqual(len(obj['contributions']),1)
        old=obj['contributions'][0]
        self.assertEqual(old['status'],'READ_DATA')
        self.assertEqual(old['read_at'],'2026-12-01T00:00:00.000000Z')
        self.assertEqual(old['age_seconds'],129600)
        self.assertEqual(old['freshness'],'STALE')
        empty=next(t for t in value['tiles'] if t['status']=='READ_EMPTY')
        missing=next(t for t in value['tiles'] if t['status']=='MISSING')
        self.assertEqual(empty['raw_count'],0);self.assertEqual(empty['age_seconds'],0)
        self.assertIsNone(missing['read_at']);self.assertIsNone(missing['age_seconds'])
        self.assertEqual(missing['freshness'],'UNKNOWN')
        self.assertEqual(value['geojson']['features'][0]['properties']['contributions'][0]['read_at'],old['read_at'])

    def test_failed_merge_keeps_observations_filter_and_selection_atomic(self):
        before=self.catalog.import_tiles(package());frozen=deepcopy(self.catalog.tiles)
        selection=deepcopy(self.catalog.selection);filters=deepcopy(self.catalog.confidence_filters)
        competing=package();competing['confidence_threshold']=.99
        competing['tiles'][0]['features'][0]['geometry']['coordinates'][0][1][0]=18.005
        with patch.object(b,'MAX_TILES',1),self.assertRaisesRegex(ValueError,'^CATALOG_LIMIT$'):
            self.catalog.import_tiles(competing)
        bad=deepcopy(competing);bad['tiles'][0]['id']='new-good-tile'
        invalid=deepcopy(bad['tiles'][0]);invalid['id']='new-bad-tile';invalid['status']='READ_EMPTY';bad['tiles'].append(invalid)
        with self.assertRaisesRegex(ValueError,'^TILE_STATUS_CONTENT_MISMATCH$'):self.catalog.import_tiles(bad)
        duplicate=package();duplicate['tiles'].append(deepcopy(duplicate['tiles'][0]))
        with self.assertRaisesRegex(ValueError,'^DUPLICATE_TILE_ID$'):self.catalog.import_tiles(duplicate)
        self.assertEqual(self.catalog.tiles,frozen)
        self.assertEqual(self.catalog.selection,selection)
        self.assertEqual(self.catalog.confidence_filters,filters)
        after=self.catalog.snapshot(NOW)
        self.assertEqual(after['geojson'],before['geojson'])
        self.assertEqual(after['status'],'ERROR_RETAINED')

    def test_temporal_versions_keep_identity_and_explicit_version_time(self):
        first=self.catalog.import_tiles(package())['objects'][0]
        p=package('v2'); p['tiles'][0]['features'][0]['geometry']['coordinates'][0][1][0]=18.005
        second=self.catalog.import_tiles(p)['objects'][0]
        self.assertEqual(first['id'],second['id'])
        self.assertEqual(len(second['versions']),2)
        self.assertFalse(second['geometry_conflict'])
        self.assertEqual(second['dataset_version'],'v2')
        selected=self.catalog.command(dict(op='SELECT',dataset_id='fixture-dataset',version='v1',at=NOW))
        self.assertEqual(selected['geojson']['features'][0]['geometry'],first['geometry'])
        selected=self.catalog.command(dict(op='SELECT',dataset_id='fixture-dataset',version='v1',at='2030-01-01T00:00:00Z'))
        self.assertEqual(selected['objects'][0]['status'],'OUTSIDE_SELECTED_INTERVAL')
        self.assertFalse(selected['geojson']['features'])
        with self.assertRaisesRegex(ValueError,'SELECTED_VERSION_NOT_IMPORTED'):
            self.catalog.command(dict(op='SELECT',dataset_id='fixture-dataset',version='absent',at=NOW))

    def test_same_object_id_in_another_dataset_stays_separate(self):
        self.catalog.import_tiles(package()); p=package(); p['dataset']['id']='other'; value=self.catalog.import_tiles(p)
        self.assertEqual(len(value['objects']),2)
        self.assertNotEqual(value['objects'][0]['id'],value['objects'][1]['id'])

    def test_wkt_holes_multipolygon_and_canonical_order(self):
        geom=b.geometry('POLYGON ((0 0,4 0,4 4,0 4,0 0),(1 1,1 2,2 2,2 1,1 1))')
        self.assertEqual(len(geom['coordinates']),2)
        multi=b.geometry('MULTIPOLYGON (((10 0,11 0,11 1,10 1,10 0)),((0 0,1 0,1 1,0 1,0 0)))')
        self.assertEqual(multi['coordinates'][0][0][0],[0,0])
        p=package(); f=p['tiles'][0]['features'][0]; del f['geometry']; f['wkt']='POLYGON ((18 59,18.01 59,18.01 59.01,18 59.01,18 59))'
        self.assertEqual(len(self.catalog.import_tiles(p)['geojson']['features']),1)

    def test_invalid_or_unsupported_topology_is_rejected(self):
        bad=[
            'POLYGON ((0 0,2 2,0 2,2 0,0 0))',
            'POLYGON ((0 0,2 0,1 0,0 0))',
            'POLYGON ((0 0,4 0,4 4,0 4,0 0),(3 3,5 3,5 5,3 5,3 3))',
            'POLYGON ((0 0,4 0,4 4,0 4,0 0),(0 1,1 1,1 2,0 2,0 1))',
            'MULTIPOLYGON (((0 0,2 0,2 2,0 2,0 0)),((1 1,3 1,3 3,1 3,1 1)))',
            'POLYGON ((179 0,-179 0,-179 1,179 1,179 0))',
            'POLYGON Z ((0 0 1,1 0 1,1 1 1,0 0 1))',
            'SRID=4326;POLYGON ((0 0,1 0,1 1,0 0))',
            'POLYGON ((0 0,1e-999 0,1 1,0 0))']
        for text in bad:
            with self.subTest(wkt=text), self.assertRaises(ValueError): b.geometry(text)

    def test_limits_nonfinite_underflow_duplicate_keys_and_work_are_bounded(self):
        for raw in ['{"x":NaN}','{"x":1e-999}','{"x":1e999}','{"x":1,"x":2}', '{"x":'+('9'*100)+'}']:
            with self.subTest(raw=raw),self.assertRaises(ValueError): b.loads(raw)
        with self.assertRaisesRegex(ValueError,'GEOMETRY_VERTEX_LIMIT|RING_VERTEX_COUNT'):
            b.geometry(dict(type='Polygon',coordinates=[[[i/1000,0] for i in range(513)]]))
        with patch.object(b,'MAX_CHECKS',0),self.assertRaisesRegex(ValueError,'TOPOLOGY_CHECK_LIMIT'):
            b.geometry(dict(type='Polygon',coordinates=[RING]))
        with self.assertRaises(ValueError): b.geometry(dict(type='Polygon',coordinates=[[[0,0],[1,0],[1,float('inf')],[0,0]]]))

    def test_failed_import_preserves_prior_sources_and_does_not_infer(self):
        before=self.catalog.import_tiles(package())
        p=package(); p['tiles'][0]['status']='READ_EMPTY'
        with self.assertRaises(ValueError):self.catalog.import_tiles(p)
        after=self.catalog.snapshot(NOW)
        self.assertEqual(before['geojson'],after['geojson'])
        self.assertEqual(after['status'],'ERROR_RETAINED')
        source=after['tiles'][0]
        self.assertEqual(source['source'],'local:tile-a');self.assertEqual(source['revision'],'r1');self.assertGreater(source['age_seconds'],86400)
        self.assertEqual(source['freshness'],'STALE')
        self.assertIsNone(b.BuildingCatalog().snapshot()['last_attempt_at'])
        self.assertEqual(after['inference'],'FOOTPRINT_ONLY')
        self.assertNotIn('height',after['geojson']['features'][0]['properties'])

    def test_public_host_command_snapshot_viewport_and_partial_keep_local_data(self):
        host=OsintHost(); self.addCleanup(host.shutdown)
        with patch('urllib.request.urlopen',side_effect=AssertionError('NETWORK_FORBIDDEN')):
            response=json.loads(host.command(json.dumps(dict(op='IMPORT',package=package()))));self.assertTrue(response['ok'])
            for value in [json.loads(host.snapshot()),json.loads(host.viewportSnapshot('{}'))]:
                self.assertEqual(value['local_buildings']['objects'][0]['object_id'],'object-1')
            for function, method in [('snapshot',host.snapshot),('viewport_snapshot',host.viewportSnapshot)]:
                with patch('backend.osint_contract.'+function,side_effect=ValueError('owned status failure')):
                    self.assertEqual(json.loads(method())['buildings'][0]['object_id'],'object-1')
            host._publish_partial(dict(status='PARTIAL',sources=[dict(id='news',status='ERROR')]))
            self.assertEqual(json.loads(host._raw)['buildings'][0]['object_id'],'object-1')
            failed=Future();failed.set_exception(ValueError('own collector exception'));host._finished(failed)
            self.assertEqual(json.loads(host._raw)['buildings'][0]['object_id'],'object-1')
            exported=json.loads(host.command('{"op":"EXPORT"}'))
            self.assertEqual(exported['result']['selection']['fixture-dataset']['version'],'v1')
            for raw in ['{"op":"FETCH","url":"https://invalid.test"}','{"op":"IMPORT","path":"C:/file"}','{"op":"SNAPSHOT","argv":[]}']:
                self.assertFalse(json.loads(host.command(raw))['ok'])
        host.shutdown();self.assertFalse(json.loads(host.command('{"op":"CLEAR"}'))['ok'])


if __name__ == '__main__':
    unittest.main()
