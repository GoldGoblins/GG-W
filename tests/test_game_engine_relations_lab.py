"""Whole experiment checks on small fields, without a GPU requirement."""
import unittest
from unittest.mock import patch

import numpy as np

from backend.game_engine_relations import VoxelDAG
from backend.game_engine_relations_lab import (explicit_layer, packed_queries,
    query_addresses, run, shared_layer, templates)


class RelationExperimentTests(unittest.TestCase):
    def test_direct_rules_and_explicit_generator_agree_at_every_small_depth(self):
        for depth in range(4):
            dag = VoxelDAG()
            for kind, tile in enumerate(templates()):
                root = shared_layer(dag, depth, kind, tile)
                self.assertTrue(np.array_equal(dag.to_words(root, depth), explicit_layer(depth, kind, tile)))

    def test_vectorized_morton_addresses_match_literal_coordinate_lookup(self):
        dag = VoxelDAG()
        words = np.random.default_rng(42).integers(0, 2**64, 64, dtype=np.uint64)
        root = dag.from_words(words, 2)
        coords = np.array([(x, y, z) for z in range(16) for y in range(16) for x in range(16)], dtype=np.uint32)
        actual = packed_queries(words, query_addresses(coords, 2))
        expected = [dag.get(root, 2, int(x), int(y), int(z)) for x, y, z in coords]
        self.assertTrue(np.array_equal(actual, expected))

    def test_small_experiment_checks_all_layers_and_negative_controls(self):
        report = run(depth=2, trials=3, queries=256, edits=16, gpu=False)
        self.assertEqual(report['status'], 'PASS')
        self.assertEqual([row['noise_fraction'] for row in report['cases']], [0, .001, .01, 1])
        for row in report['cases']:
            self.assertEqual(row['mismatches'], 0)
            self.assertEqual(row['voxel_bits_checked'], 6 * 16**3)
            self.assertIn('bitpacked_whole_result_cache', row['warm_boolean_ms'])
        self.assertGreater(report['cases'][-1]['storage']['retained_bytes'], report['cases'][0]['storage']['retained_bytes'])

    def test_budget_stop_stays_partial_instead_of_relaxing_scope(self):
        with patch('backend.game_engine_relations_lab.VoxelDAG', side_effect=lambda **_: VoxelDAG(max_nodes=2)):
            report = run(depth=2, trials=3, queries=256, edits=0, gpu=False)
        self.assertEqual(report['status'], 'PARTIAL')
        self.assertTrue(all(row['status'] == 'BUDGET_STOP' for row in report['cases']))
        self.assertEqual(len(report['cases']), 4)

    def test_invalid_work_sizes_are_rejected(self):
        for kwargs in ({'depth': 7}, {'depth': True}, {'trials': 3.5}, {'queries': 257}, {'edits': 1025}):
            with self.assertRaises(ValueError):
                run(gpu=False, **kwargs)


if __name__ == '__main__':
    unittest.main()
