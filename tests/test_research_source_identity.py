"""Identity/provenance failures using owned, budgeted local fixtures only."""
from contextlib import ExitStack
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from backend import research_desk as desk, research_workbench as wb
from backend import research_source_identity as identity
from backend.test_artifact_budget import ArtifactBudget


class SourceIdentityTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.outer = Path(self.stack.enter_context(tempfile.TemporaryDirectory(prefix='gg-source-provenance-')))
        self.budget = self.stack.enter_context(ArtifactBudget(self.outer))
        self.stack.enter_context(patch.object(desk, 'ROOT', self.budget.path / 'desk'))

    def observe(self, source='https://github.com/old/repo', text='Exact retained statement', provenance=None):
        return wb.observe('source-test', source, text, provenance=provenance)

    def reference(self, observation, quote, offset=None):
        result = dict(session=observation['session'], observation_id=observation['observation_id'],
                      version=observation['version'], quote=quote)
        if offset is not None:
            result['offset'] = offset
        return result

    def card(self, observation):
        return wb.source_card('OBSERVATION', observation['observation_id'])

    def test_post_number_groups_handles_media_and_i_web_but_keeps_all_origins(self):
        urls = ['https://twitter.com/Owner/status/123?s=20#first',
                'https://x.com/Other/status/123', 'https://x.com/i/web/status/123',
                'https://mobile.x.com/Third/status/123/photo/1?view=media']
        batch = wb.create_batch('Posts', urls)
        self.assertEqual((batch['unique'], batch['duplicates']), (1, 3))
        item = wb.snapshot(batch['batch_id'])['items'][0]
        self.assertEqual(item['url'], 'https://x.com/i/web/status/123')
        self.assertEqual([origin['original_url'] for origin in item['origins']], urls)
        self.assertEqual(item['origins'][0]['discovery_anchor'], 'first')
        self.assertNotEqual(identity.public_url(urls[0]), identity.public_url('https://x.com/a/status/124'))

    def test_repo_groups_versions_files_and_reads_stay_separate(self):
        first, second = 'a' * 40, 'b' * 40
        paths = ['https://github.com:443/Owner/Repo.git/', 'https://github.com/owner/repo',
                 'https://github.com/Owner/Repo/blob/' + first + '/src/A.py',
                 'https://github.com/owner/repo/blob/' + second + '/src/A.py',
                 'https://github.com/owner/repo/blob/' + first + '/src/a.py']
        descriptors = [identity.describe(url) for url in paths]
        self.assertEqual(len({item['resource_key'] for item in descriptors}), 1)
        self.assertEqual(len({item['document_key'] for item in descriptors}), 4)
        self.assertEqual(descriptors[2]['url_revision'], first)
        self.assertEqual(descriptors[2]['url_revision_kind'], 'URL_COMMIT')
        branch = identity.describe('https://github.com/owner/repo/blob/feature/topic/src/A.py')
        self.assertEqual(branch['url_revision_kind'], 'URL_REF_UNVERIFIED')
        one = self.observe(paths[2], 'Same content')
        two = self.observe(paths[2], 'Same content')
        self.assertNotEqual(one['observation_id'], two['observation_id'])
        self.assertEqual(one['version'], two['version'])

    def test_ingest_public_commit_does_not_collapse_and_generic_scrub_stays(self):
        results = []
        for revision in ('a' * 40, 'b' * 40):
            results.append(desk.ingest_source(dict(title='Commit', origin='  https://github.com/a/b/commit/' + revision + '  ',
                                                  content='Same body', remember=False)))
        self.assertNotEqual(results[0]['source_id'], results[1]['source_id'])
        self.assertEqual(desk._scrub('a' * 40), '[ID]')
        with desk._db() as db:
            origins = [row['origin'] for row in db.execute('SELECT origin FROM sources')]
        self.assertTrue(any('a' * 40 in origin for origin in origins))
        self.assertTrue(any('b' * 40 in origin for origin in origins))

    def test_credential_urls_and_nested_secrets_never_persist(self):
        bad = ['  https://user:private@example.org/  ', 'https://user:private@example.org/', 'https://example.org/?access_token=private',
               'https://example.org/#token=private', 'https://example.org/path/ghp_' + 'A' * 24]
        for url in bad:
            for invoke in (lambda: desk.ingest_source(dict(origin=url, content='body')),
                           lambda: wb.create_batch('Bad', ['https://example.org/safe', url]),
                           lambda: self.observe(url)):
                with self.assertRaises(ValueError):
                    invoke()
        saved = self.observe(provenance=dict(document_revision='token=private',
                            collection=dict(extent='password=private', access_gaps=['api_key=private'])))
        card = self.card(saved)
        self.assertNotIn('private', json.dumps(card))
        with wb._db() as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM sources').fetchone()[0], 0)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM wb_batches').fetchone()[0], 0)

    def test_collection_revision_citations_and_queue_coverage_join_without_conflating(self):
        batch = wb.create_batch('Repo', ['https://github.com/old/repo#readme'])['batch_id']
        wb.control_batch(batch, 'resume')
        item = wb.claim_source(batch)
        saved = wb.complete_source(item['item_id'], item['lease'], 'READ', 'Only README',
            'Exact support', coverage={'TEXT':dict(state='READ', note='README text')},
            provenance=dict(document_revision='release-1', read_at='2020-01-02T03:04:05+01:00',
                collection=dict(limits=dict(max_files=3, max_bytes=512), reviewed_files=1,
                    extent='README only', omissions=['src/ not reviewed'], access_gaps=['Video unavailable'])))
        original = wb.observation(batch, saved['observation_id'], offset=0)
        claim = wb.create_claim('task', 'A bounded claim')['claim_id']
        citation = wb.cite_claim(claim, batch, saved['observation_id'], 'Exact support', limitation='README only')
        card = self.card(original)
        self.assertEqual(card['provenance']['document_revision_kind'], 'DECLARED')
        self.assertEqual(card['provenance']['collection']['reviewed_files'], 1)
        self.assertEqual(card['citations'][0]['id'], citation['citation_id'])
        self.assertEqual(card['citations'][0]['relation'], 'SUPPORTS')
        self.assertEqual(card['queue_items'][0]['coverage']['TEXT']['state'], 'READ')
        self.assertEqual(card['queue_items'][0]['coverage']['VIDEO']['state'], 'UNKNOWN')
        self.assertEqual(card['queue_items'][0]['original_url'], 'https://github.com/old/repo#readme')
        self.assertEqual(card['read_at'], '2020-01-02T03:04:05+01:00')
        self.assertEqual(card['read_at_kind'], 'DECLARED')
        self.assertNotEqual(card['provenance']['document_revision'], card['read_version'])

    def test_missing_collection_is_unknown_and_new_read_does_not_union_extent(self):
        first = self.observe(text='First', provenance=dict(collection=dict(reviewed_files=1, extent='One file')))
        second = self.observe(text='Second')
        self.assertEqual(self.card(first)['provenance']['collection']['reviewed_files'], 1)
        self.assertIsNone(self.card(second)['provenance']['collection']['reviewed_files'])
        self.assertEqual(self.card(second)['provenance']['state'], 'UNKNOWN')
        for invalid in (True, -1, 1.5, '2'):
            with self.assertRaisesRegex(ValueError, 'COUNT_INVALID'):
                self.observe(provenance=dict(collection=dict(reviewed_files=invalid)))

    def test_metadata_validation_is_atomic_and_bounded(self):
        for invalid in (dict(collection=dict(limits={'max_files':True})),
                        dict(collection=dict(access_gaps=['x'] * 65)),
                        dict(collection=dict(unknown='x')),
                        dict(collection=dict(extent='x' * 2001)),
                        dict(document_revision='x' * 257), dict(verified=True)):
            with self.assertRaises(ValueError):
                self.observe(provenance=invalid)
        with wb._db() as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM wb_observations').fetchone()[0], 0)

    def test_redirect_lifecycle_and_recommendation_need_independent_exact_evidence(self):
        target = 'https://github.com/new/repo'
        quote = 'Repository moved to ' + target + ' and is archived.'
        proof = self.observe(text=quote)
        reference = self.reference(proof, quote)
        saved = self.observe(provenance=dict(destination=dict(url=target, relationship='REDIRECT', evidence=reference),
                                            lifecycle=dict(state='ARCHIVED', evidence=reference)))
        card = self.card(saved)
        self.assertEqual(card['provenance']['destination']['canonical_url'], target)
        self.assertEqual(card['provenance']['destination']['state'], 'SOURCE_BOUND')
        self.assertEqual(card['provenance']['lifecycle']['state'], 'ARCHIVED')
        recommended = self.observe(provenance=dict(destination=dict(url=target, relationship='RECOMMENDS', evidence=reference)))
        self.assertEqual(self.card(recommended)['provenance']['destination']['canonical_url'], '')
        self.assertEqual(self.card(recommended)['provenance']['destination']['related_url'], target)
        self.assertEqual(self.card(recommended)['provenance']['lifecycle']['state'], 'UNKNOWN')
        with wb._db() as db:
            db.execute('UPDATE wb_observations SET body=? WHERE id=?', ('Changed', proof['observation_id']))
        stale = self.card(saved)['provenance']
        self.assertEqual(stale['destination']['canonical_url'], '')
        self.assertEqual(stale['destination']['state'], 'UNKNOWN')
        self.assertEqual(stale['lifecycle']['state'], 'UNKNOWN')
        self.assertEqual(stale['destination']['historical_assertion']['url'], target)

    def test_bad_destination_evidence_rejected_without_partial_observation(self):
        target = 'https://github.com/new/repo'
        quote = 'Moved to ' + target
        proof = self.observe(text=quote + '\n' + quote)
        reference = self.reference(proof, quote)
        for edited in (reference, {**reference,'session':'wrong'},
                       {**reference,'version':'0'*64}, {**reference,'observation_id':'missing'},
                       {**reference,'quote':'not present'}):
            with self.assertRaises(ValueError):
                self.observe(provenance=dict(destination=dict(url=target, relationship='REDIRECT', evidence=edited)))
        valid = self.observe(provenance=dict(destination=dict(url=target, relationship='REDIRECT',
                                                              evidence={**reference, 'offset':0})))
        self.assertEqual(self.card(valid)['provenance']['destination']['state'], 'SOURCE_BOUND')
        with self.assertRaisesRegex(ValueError, 'UNRELATED'):
            self.observe('https://github.com/unrelated/repo', provenance=dict(lifecycle=dict(state='ARCHIVED',
                         evidence={**reference,'offset':0})))

    def test_additive_migration_preserves_duplicate_ids_observations_and_citations(self):
        with desk._db() as db:
            now = desk._now()
            db.execute('INSERT INTO wb_batches VALUES(?,?,?,?,?)', ('legacy','Legacy','PAUSED',now,now))
            for position, handle in enumerate(('Old','Different')):
                url = 'https://x.com/' + handle + '/status/123'
                obs = 'old-observation-' + str(position)
                body = 'Old exact quotation ' + str(position)
                db.execute('INSERT INTO wb_items(id,batch_id,position,url,state,observation_id) VALUES(?,?,?,?,?,?)',
                           ('old-item-'+str(position),'legacy',position,url,'READ',obs))
                db.execute('INSERT INTO wb_observations VALUES(?,?,?,?,?,?,?,?,?)',
                           (obs,'legacy',url,desk._sha(body),'Old',body,None,0,now))
        statement = wb.create_claim('task','Legacy source still supports')['claim_id']
        cited = wb.cite_claim(statement,'legacy','old-observation-0','Old exact quotation 0')
        first = wb.snapshot('legacy')['items']
        self.assertEqual(first, wb.snapshot('legacy')['items'])
        self.assertEqual([item['id'] for item in first], ['old-item-0','old-item-1'])
        card = wb.source_card('OBSERVATION','old-observation-0')
        self.assertEqual(card['citations'][0]['id'], cited['citation_id'])
        self.assertEqual(card['citations'][0]['state'], 'CURRENT')
        self.assertEqual(card['provenance']['state'], 'UNKNOWN')
        self.assertEqual(identity.describe('https://github.com/a/b/commit/[ID]')['identity_state'],
                         'LEGACY_UNRECOVERABLE')

    def test_unified_search_pagination_totals_and_excerpt_limits(self):
        source = desk.ingest_source(dict(title='Needle indexed file', kind='CODE', origin='local.py', content='Needle code'))
        observed = self.observe('https://example.org/article', 'Needle web text')
        page = wb.source_cards('Needle', limit=1)
        self.assertEqual(page['total'], 2)
        self.assertTrue(page['truncated'])
        second = wb.source_cards('Needle', offset=1, limit=1)
        self.assertNotEqual(page['cards'][0]['record_id'], second['cards'][0]['record_id'])
        all_cards = wb.source_cards('Needle')['cards']
        self.assertEqual({card['kind'] for card in all_cards}, {'SOURCE','OBSERVATION'})
        indexed = wb.source_card('SOURCE',source['source_id'])
        self.assertIsNone(indexed['read_at'])
        self.assertEqual(indexed['material_state'], 'EXCERPT_ONLY')
        self.assertEqual(self.card(observed)['material_state'], 'CURRENT')
        self.assertEqual({card['original_origin'] for card in all_cards}, {'local.py','https://example.org/article'})

    def test_many_citations_have_exact_total_and_explicit_truncation(self):
        saved = self.observe(text='Shared exact quote')
        for index in range(20):
            claim = wb.create_claim('task', 'Claim '+str(index))['claim_id']
            wb.cite_claim(claim,saved['session'],saved['observation_id'],'Shared exact quote')
        first = wb.source_card('OBSERVATION',saved['observation_id'],limit=4)
        last = wb.source_card('OBSERVATION',saved['observation_id'],offset=16,limit=4)
        self.assertEqual((first['citations_total'],len(first['citations'])), (20,4))
        self.assertTrue(first['citations_truncated'])
        self.assertTrue(last['citations_truncated'])
        self.assertFalse({c['id'] for c in first['citations']} & {c['id'] for c in last['citations']})

    def test_provenance_corruption_does_not_change_body_or_citation_identity(self):
        saved = self.observe(provenance=dict(document_revision='v1'))
        claim = wb.create_claim('task','Claim')['claim_id']
        citation = wb.cite_claim(claim,saved['session'],saved['observation_id'],'Exact retained statement')
        with wb._db() as db:
            metadata = json.loads(db.execute('SELECT provenance_json FROM wb_observation_provenance WHERE observation_id=?',
                                  (saved['observation_id'],)).fetchone()[0])
            metadata['record']['document_revision'] = 'v2'
            db.execute('UPDATE wb_observation_provenance SET provenance_json=? WHERE observation_id=?',
                       (json.dumps(metadata),saved['observation_id']))
        card = self.card(saved)
        self.assertEqual(card['provenance']['state'],'STALE')
        self.assertEqual(card['read_version'],saved['version'])
        self.assertEqual(card['citations'][0]['id'],citation['citation_id'])
        self.assertEqual(card['citations'][0]['state'],'CURRENT')


    def test_old_writer_keeps_nine_column_observation_insert_after_metadata_migration(self):
        self.observe(provenance=dict(document_revision='new-schema'))
        with desk._db() as db:
            now, body = desk._now(), 'Old writer body'
            db.execute('INSERT INTO wb_observations VALUES(?,?,?,?,?,?,?,?,?)',
                       ('old-writer','source-test','https://github.com/old/repo',desk._sha(body),'Old writer',body,None,0,now))
        self.assertEqual(wb.observation('source-test','old-writer',offset=0)['text'],body)
        self.assertEqual(wb.source_card('OBSERVATION','old-writer')['provenance']['state'],'UNKNOWN')

    def test_metadata_cannot_be_rebound_between_identical_body_reads(self):
        first=self.observe(provenance=dict(document_revision='first',collection=dict(reviewed_files=1)))
        second=self.observe(provenance=dict(document_revision='second',collection=dict(reviewed_files=2)))
        self.assertEqual(first['version'],second['version'])
        with wb._db() as db:
            raw=db.execute('SELECT provenance_json FROM wb_observation_provenance WHERE observation_id=?',
                           (first['observation_id'],)).fetchone()[0]
            db.execute('UPDATE wb_observation_provenance SET provenance_json=? WHERE observation_id=?',
                       (raw,second['observation_id']))
        self.assertEqual(self.card(second)['provenance']['state'],'STALE')
        self.assertEqual(self.card(first)['provenance']['collection']['reviewed_files'],1)

    def test_historical_read_labels_later_queue_coverage_as_current_state(self):
        batch=wb.create_batch('History',['https://github.com/old/repo'])['batch_id']
        wb.control_batch(batch,'resume')
        first=wb.claim_source(batch)
        saved=wb.complete_source(first['item_id'],first['lease'],'READ','First text only','First text',
                                coverage=dict(TEXT=dict(state='READ',note='First text'),
                                              VIDEO=dict(state='PARTIAL',note='Excerpt only')))
        wb.retry_source(first['item_id'])
        retry=wb.claim_source(batch)
        wb.complete_source(retry['item_id'],retry['lease'],'READ','Later video','Video evidence',
                           coverage=dict(VIDEO=dict(state='READ',note='Later full video')))
        card=wb.source_card('OBSERVATION',saved['observation_id'])
        self.assertTrue(card['queue_coverage_scope'].startswith('CURRENT_QUEUE_STATE'))
        history=card['queue_items'][0]['coverage']['VIDEO']['history']
        self.assertEqual([event['state'] for event in history],['PARTIAL','READ'])
        self.assertEqual(history[0]['evidence'][0]['observation_id'],saved['observation_id'])
        self.assertNotEqual(history[1]['evidence'][0]['observation_id'],saved['observation_id'])

    def test_unsafe_legacy_queue_is_sanitized_without_breaking_other_records(self):
        token='ghp_'+'A'*24
        with desk._db() as db:
            now=desk._now()
            db.execute('INSERT INTO wb_batches VALUES(?,?,?,?,?)',('unsafe-legacy','Old','RUNNING',now,now))
            for number,url in enumerate(('https://example.org/'+token,'https://example.org/safe')):
                db.execute('INSERT INTO wb_items(id,batch_id,position,url,state) VALUES(?,?,?,?,?)',
                           ('legacy-'+str(number),'unsafe-legacy',number,url,'PENDING'))
        items=wb.snapshot('unsafe-legacy')['items']
        self.assertEqual([item['id'] for item in items],['legacy-0','legacy-1'])
        self.assertEqual(items[0]['identity']['identity_state'],'UNSAFE_LEGACY')
        self.assertNotIn(token,json.dumps(items))
        wb.link_batch('legacy-task','unsafe-legacy')
        self.assertNotIn(token,json.dumps(wb.task_coverage('legacy-task')))
        self.assertEqual(wb.source_parts('legacy-0')['id'],'legacy-0')
        claimed=wb.claim_source('unsafe-legacy')
        self.assertEqual(claimed['status'],'SOURCE_ADDRESS_UNSAFE')
        self.assertNotIn(token,json.dumps(claimed))
        with desk._db() as db:
            self.assertEqual(db.execute('SELECT state FROM wb_items WHERE id=?',('legacy-0',)).fetchone()[0],'PENDING')

    def test_record_time_never_implies_actual_read_time_and_explicit_time_is_declared(self):
        historical=self.observe(text='Previously collected material')
        unknown=self.card(historical)
        self.assertTrue(unknown['recorded_at'])
        self.assertIsNone(unknown['read_at'])
        self.assertEqual(unknown['read_at_kind'],'UNKNOWN')
        supplied='2001-02-03T04:05:06.123456+02:00'
        declared=self.card(self.observe(text='Earlier review',provenance=dict(read_at=supplied)))
        self.assertEqual(declared['read_at'],supplied)
        self.assertEqual(declared['read_at_kind'],'DECLARED')
        self.assertNotEqual(declared['read_at'],declared['recorded_at'])
        for invalid in ('2001-02-03T04:05:06', 'not-a-time', '', True, 42):
            with self.assertRaises(ValueError):
                self.observe(provenance=dict(read_at=invalid))

    def test_legacy_local_and_masked_id_tokens_never_escape_descriptor_fields(self):
        token='ghp_'+'B'*24
        origins=['LOCAL '+token,'https://github.com/a/b/commit/[ID]#'+token]
        with desk._db() as db:
            for index,origin in enumerate(origins):
                body='Earlier indexed material'
                db.execute('INSERT INTO sources VALUES(?,?,?,?,?,?,?)',
                           ('legacy-secret-'+str(index),'Legacy','TEXT',origin,desk._sha(body),body,desk._now()))
        cards=wb.source_cards()['cards']
        self.assertEqual(len(cards),2)
        self.assertNotIn(token,json.dumps(cards))
        for index in range(2):
            card=wb.source_card('SOURCE','legacy-secret-'+str(index))
            self.assertEqual(card['identity']['identity_state'],'UNSAFE_LEGACY')
            self.assertNotIn(token,json.dumps(card))

if __name__ == '__main__':
    unittest.main()
