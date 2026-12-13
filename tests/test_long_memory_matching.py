"""Separate language and measured-diversity fixtures for the pure memory matcher."""
from contextlib import ExitStack
from copy import deepcopy
import math
from pathlib import Path
import tempfile
import unittest

from backend import long_memory_matching as matching
from backend.test_artifact_budget import ArtifactBudget


def row(identity, statement, **extra):
    return dict({"lesson_id": identity, "statement": statement, "support": 1}, **extra)


def diversity_fixture():
    # Frozen before ranking: four near-duplicate A excerpts dominate support;
    # B and C cover two other relevant aspects, D is a weak incidental match.
    examples = [row('a'+str(i), 'Cache storage build tuning repeat sibling '+str(i),
                    source_id='document-A', aspect='build', score=300) for i in range(4)]
    for item in examples:
        item['support'] = 100
    examples.extend([
        row('b', 'Cache runtime workers latency limits', source_id='document-B', aspect='runtime', score=2),
        row('c', 'Cache storage capacity disk allocations', source_id='document-C', aspect='storage', score=2),
        row('d', 'Cache botany horticulture flowers', source_id='document-D', aspect='incidental', score=10**9),
        row('z', 'Botany flowers gardening sunlight', source_id='document-Z', aspect='irrelevant', score=10**9),
    ])
    examples[-1]['support'] = 10**9
    return examples


class LongMemoryMatchingTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        scratch = self.stack.enter_context(tempfile.TemporaryDirectory(prefix='gg-memory-matching-'))
        self.budget = self.stack.enter_context(ArtifactBudget(Path(scratch)))

    def test_unicode_case_accent_and_original_identity_are_separate(self):
        cases = [
            ('aterstallning', 'Återställning av sökvägar', 'ACCENT_FOLDED'),
            ('resume', 'Résumé détaillé du projet', 'ACCENT_FOLDED'),
            ('résumé', 'Résumé détaillé du projet', 'EXACT'),
            ('STRASSE', 'Straße über den Fluss', 'EXACT'),
            ('uber', 'Straße über den Fluss', 'ACCENT_FOLDED'),
            ('μνημη', 'Η μνήμη παραμένει τοπική', 'ACCENT_FOLDED'),
            ('مكتبة', 'مَكْتَبَة محلية للمشروع', 'ACCENT_FOLDED'),
            ('ПРОЕКТ', 'Проект использует локальную память', 'EXACT'),
            ('CAFÉ', 'Cafe\u0301 local journal', 'EXACT'),
        ]
        for query, statement, mode in cases:
            with self.subTest(query=query):
                original = [row('original-identity', statement)]
                before = deepcopy(original)
                result = matching.select(query, original)
                self.assertEqual(len(result['hits']), 1, result)
                self.assertEqual(result['hits'][0]['match_mode'], mode)
                self.assertEqual(result['hits'][0]['statement'], statement)
                self.assertEqual(result['hits'][0]['lesson_id'], 'original-identity')
                self.assertEqual(original, before)
                self.assertEqual(result['metadata']['uncertainty'], matching.UNCERTAINTY)

    def test_bounded_prefix_and_infix_matching_across_languages(self):
        for query, text in [('minnes', 'Minnesposter med ursprung'),
                            ('biblioth', 'Bibliothèque municipale'),
                            ('проект', 'Проекты сохраняются локально'),
                            ('garten', 'Vorgarten mit Blumen')]:
            with self.subTest(query=query):
                hit = matching.select(query, [row('partial', text)])['hits'][0]
                self.assertEqual(hit['match_mode'], 'PARTIAL')
                self.assertLess(hit['lexical_score'], 1.)

    def test_short_substrings_cjk_and_semantic_paraphrases_remain_unknown(self):
        cases = [('art', 'Cartography and atlas'), ('port', 'Support documentation'),
                 ('東京', '東京駅東口'), ('東京駅', '東京駅東口'),
                 ('disconnect motor internet', 'Keep engine offline')]
        for query, text in cases:
            with self.subTest(query=query):
                result = matching.select(query, [row('unmatched', text)])
                self.assertEqual(result['hits'], [])
                self.assertEqual(result['metadata']['uncertainty'], matching.UNCERTAINTY)
        self.assertEqual(len(matching.select('東京駅', [row('exact', '東京駅')])['hits']), 1)

    def test_legacy_tokens_expand_candidates_without_rewriting_display(self):
        candidate = row('legacy', 'A short retained display', tokens=['återställning', 'bibliothèque'])
        original = deepcopy(candidate)
        self.assertEqual(matching.select('aterstallning', [candidate])['hits'][0]['match_mode'], 'ACCENT_FOLDED')
        self.assertEqual(matching.select('biblioth', [candidate])['hits'][0]['match_mode'], 'PARTIAL')
        self.assertEqual(candidate, original)

    def test_mmr_measures_more_relevant_aspects_and_sources_than_support_sort(self):
        fixture = diversity_fixture()
        before = deepcopy(fixture)
        result = matching.select('cache storage runtime build', fixture, limit=3)
        hits, metadata = result['hits'], result['metadata']
        baseline = sorted([item for item in fixture if item['aspect'] in {'build', 'runtime', 'storage'}],
                          key=lambda item: (-item['score'], item['lesson_id']))[:3]
        self.assertEqual([hit['lesson_id'] for hit in hits], ['a0', 'b', 'c'])
        self.assertEqual({hit['aspect'] for hit in hits}, {'build', 'runtime', 'storage'})
        self.assertEqual(len({item['aspect'] for item in baseline}), 1)
        self.assertEqual(metadata['unique_source_groups'], 3)
        self.assertEqual(metadata['baseline_unique_source_groups'], 1)
        self.assertLess(metadata['mean_pair_similarity'], metadata['baseline_mean_pair_similarity'])
        self.assertTrue(all(hit['lexical_score'] >= metadata['relevance_floor'] for hit in hits))
        self.assertEqual(metadata['eligible_count'], 6)
        self.assertEqual(fixture, before)
        self.budget.check_budget()

    def test_relevance_guard_ignores_incidental_and_zero_match_high_support(self):
        result = matching.select('cache storage runtime build', diversity_fixture(), limit=6)
        identities = {hit['lesson_id'] for hit in result['hits']}
        self.assertNotIn('d', identities)
        self.assertNotIn('z', identities)
        self.assertEqual(len(identities), 6)

    def test_unrelated_index_tokens_cannot_disguise_duplicate_display_passages(self):
        candidates = diversity_fixture()
        for index, candidate in enumerate(candidates[:4]):
            candidate['tokens'] = ['variant'+str(index)+'term'+str(n) for n in range(12)]
        result = matching.select('cache storage runtime build', candidates, limit=3)
        self.assertEqual([hit['lesson_id'] for hit in result['hits']], ['a0', 'b', 'c'])
        self.assertEqual(result['metadata']['unique_source_groups'], 3)

    def test_selection_is_stable_and_limit_prefix_is_consistent(self):
        candidates = diversity_fixture()
        short = matching.select('cache storage runtime build', candidates, limit=2)['hits']
        larger = matching.select('cache storage runtime build', list(reversed(candidates)), limit=6)['hits']
        self.assertEqual([hit['lesson_id'] for hit in short], [hit['lesson_id'] for hit in larger[:2]])
        self.assertEqual([hit['diversity_rank'] for hit in larger], list(range(1, 7)))

    def test_unknown_generic_source_and_motor_do_not_fabricate_diversity(self):
        candidates = [row(str(i), 'Memory cache limits', source_id=source,
                          source_revision='revision'+str(i), motor='GPT_TUI' if i%2 else 'GROK_TUI')
                      for i, source in enumerate(['memory:semantic', 'local:remember', 'UNKNOWN', '',
                                                  ' memory:semantic ', ' local:remember:row '])]
        result = matching.select('memory cache', candidates)
        self.assertEqual(result['metadata']['unique_source_groups'], 0)
        self.assertEqual(result['metadata']['unknown_source_groups'], len(candidates))

    def test_state_candidate_and_pending_evidence_remain_atomic(self):
        current = row('state', 'Port 32; later change is unclear', tokens=['port', 'cache'],
                      state_status='STATE?', subject_key='cache.port', source_line_start=9,
                      source_line_end=9, quote='The port may change later', pending_evidence=[{'quote': 'Unclear new port'}])
        inactive = row('old', 'Port 64 cache', state_status='INACTIVE', support=10**4)
        hit = matching.select('port cache', [inactive, current])['hits'][0]
        for name in ('state_status', 'subject_key', 'quote', 'pending_evidence', 'source_line_start', 'source_line_end'):
            self.assertEqual(hit[name], current[name])
        self.assertEqual(hit['lesson_id'], 'state')

    def test_query_candidate_and_feature_bounds_are_reported(self):
        outside = [row(str(i), 'Unrelated gardening flowers') for i in range(matching.MAX_CANDIDATES)]
        outside.append(row('outside', 'Specific lantern'))
        result = matching.select('specific lantern', outside)
        self.assertEqual(result['hits'], [])
        self.assertTrue(result['metadata']['truncated'])
        self.assertEqual(result['metadata']['candidate_count'], matching.MAX_CANDIDATES)
        feature = matching.select('lantern', [row('big', 'lantern '+('x'*(matching.MAX_TEXT_CHARS+1)))])
        self.assertTrue(feature['metadata']['feature_truncated'])
        self.assertTrue(feature['metadata']['truncated'])
        long_query = matching.select('lantern '*100, [row('one', 'Lantern')])
        self.assertTrue(long_query['metadata']['truncated'])

    def test_duplicate_ids_limits_invalid_scores_and_large_support_are_bounded(self):
        large = row('one', 'Lantern report', score=float('nan'))
        large['support'] = 10**1000
        result = matching.select('lantern', [large, deepcopy(large)], limit=1)
        self.assertEqual(len(result['hits']), 1)
        self.assertTrue(math.isfinite(result['hits'][0]['score']))
        self.assertEqual(result['metadata']['duplicate_ids_omitted'], 1)
        for invalid in (True, -1, 7, 1.5):
            with self.subTest(limit=invalid), self.assertRaisesRegex(ValueError, 'MATCH_REQUEST_INVALID'):
                matching.select('lantern', [], limit=invalid)


if __name__ == '__main__':
    unittest.main()
