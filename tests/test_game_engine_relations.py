"""Exact relation-DAG behavior against explicit uint64 and coordinate oracles.

All fixtures stay in RAM. These checks establish results, sharing and bounded
allocation; they make no throughput, energy or general-computation claims.
"""
from __future__ import annotations

from array import array
from pathlib import Path
import random
import sys
import unittest

PROJECT = Path(__file__).resolve().parents[1]
if str(PROJECT) not in sys.path:
    sys.path.insert(0, str(PROJECT))

from backend.game_engine_relations import RelationBudgetError, VoxelDAG

FULL = (1 << 64) - 1


def brick_index(depth, x, y, z):
    """Independent Z-order address of a 4x4x4 brick in an explicit array."""
    bx, by, bz = x // 4, y // 4, z // 4
    return sum(
        (((bx >> bit) & 1) << (3 * bit))
        | (((by >> bit) & 1) << (3 * bit + 1))
        | (((bz >> bit) & 1) << (3 * bit + 2))
        for bit in range(depth)
    )


def write_point(words, depth, x, y, z, value):
    index = brick_index(depth, x, y, z)
    mask = 1 << (16 * (z % 4) + 4 * (y % 4) + x % 4)
    words[index] = (words[index] | mask) if value else (words[index] & (FULL ^ mask))


def point_words(depth, occupied):
    words = array("Q", [0]) * (8 ** depth)
    for x, y, z in occupied:
        write_point(words, depth, x, y, z, True)
    return words


class RelationDAGTests(unittest.TestCase):
    def assert_words(self, dag, root, depth, expected):
        actual = list(dag.to_words(root, depth))
        self.assertEqual(actual, list(expected))
        self.assertEqual(dag.count(root, depth), sum(word.bit_count() for word in expected))

    def test_explicit_morton_octants_and_local_leaf_bit_order(self):
        # Literal address/coordinate pairs catch axis swaps and reversed
        # hierarchy order without relying solely on a round-trip oracle.
        addresses = (
            (0, (0, 0, 0)), (1, (4, 0, 0)), (2, (0, 4, 0)),
            (4, (0, 0, 4)), (7, (4, 4, 4)), (8, (8, 0, 0)),
            (16, (0, 8, 0)), (32, (0, 0, 8)), (63, (12, 12, 12)),
        )
        for address, coordinate in addresses:
            with self.subTest(address=address):
                dag = VoxelDAG()
                words = array("Q", [0]) * 64
                words[address] = 1
                root = dag.from_words(words, 2)
                self.assertEqual(dag.count(root, 2), 1)
                self.assertTrue(dag.get(root, 2, *coordinate))
                self.assert_words(dag, root, 2, words)
        for bit in (0, 1, 3, 4, 15, 16, 31, 32, 63):
            with self.subTest(bit=bit):
                dag = VoxelDAG()
                root = dag.from_words([1 << bit], 0)
                coordinate = (bit % 4, (bit // 4) % 4, bit // 16)
                self.assertTrue(dag.get(root, 0, *coordinate))
                self.assertEqual(dag.count(root, 0), 1)

    def test_random_and_xor_match_explicit_uint64_arrays_exactly(self):
        for depth in range(4):
            for seed in (17, 981):
                with self.subTest(depth=depth, seed=seed):
                    rng = random.Random(seed + depth)
                    a = array("Q", (rng.getrandbits(64) for _ in range(8 ** depth)))
                    b = array("Q", (rng.getrandbits(64) for _ in range(8 ** depth)))
                    original_a, original_b = list(a), list(b)
                    dag = VoxelDAG()
                    ar, br = dag.from_words(a, depth), dag.from_words(b, depth)
                    self.assert_words(dag, ar, depth, a)
                    self.assert_words(dag, br, depth, b)
                    for op, expected in (
                        ("AND", array("Q", (x & y for x, y in zip(a, b)))),
                        ("XOR", array("Q", (x ^ y for x, y in zip(a, b)))),
                    ):
                        result = dag.apply(op, ar, br, depth)
                        self.assert_words(dag, result, depth, expected)
                        self.assertEqual(dag.apply(op, br, ar, depth), result)
                    self.assert_words(dag, ar, depth, original_a)
                    self.assert_words(dag, br, depth, original_b)
                    self.assertEqual(list(a), original_a)
                    self.assertEqual(list(b), original_b)

    def test_get_matches_independent_coordinate_field_across_all_boundaries(self):
        depth, side = 2, 16
        occupied = {
            (x, y, z)
            for z in range(side) for y in range(side) for x in range(side)
            if (13 * x + 7 * y + 3 * z) % 11 in (0, 1, 7)
        }
        words = point_words(depth, occupied)
        dag = VoxelDAG()
        root = dag.from_words(words, depth)
        self.assertEqual(dag.count(root, depth), len(occupied))
        for z in range(side):
            for y in range(side):
                for x in range(side):
                    self.assertEqual(bool(dag.get(root, depth, x, y, z)), (x, y, z) in occupied,
                                     (x, y, z))

    def test_uniform_constants_and_boolean_identities_at_every_depth(self):
        dag = VoxelDAG()
        for depth in range(7):
            with self.subTest(depth=depth):
                side = 4 << depth
                self.assertEqual(dag.count(0, depth), 0)
                self.assertEqual(dag.count(1, depth), side ** 3)
                for coordinate in ((0, 0, 0), (side - 1, side - 1, side - 1),
                                   (side // 2, side // 2 - 1, 3)):
                    self.assertFalse(dag.get(0, depth, *coordinate))
                    self.assertTrue(dag.get(1, depth, *coordinate))
                self.assertEqual(dag.apply("AND", 0, 1, depth), 0)
                self.assertEqual(dag.apply("AND", 1, 1, depth), 1)
                self.assertEqual(dag.apply("XOR", 1, 1, depth), 0)
                self.assertEqual(dag.apply("XOR", 0, 1, depth), 1)
        for depth in range(4):
            self.assertEqual(dag.from_words([0] * (8 ** depth), depth), 0)
            self.assertEqual(dag.from_words([FULL] * (8 ** depth), depth), 1)

    def test_single_voxel_edit_preserves_original_and_restores_canonical_root(self):
        depth, side = 2, 16
        rng = random.Random(671)
        original = array("Q", (rng.getrandbits(64) for _ in range(8 ** depth)))
        dag = VoxelDAG()
        root = dag.from_words(original, depth)
        for coordinate in ((0, 0, 0), (3, 4, 7), (4, 3, 8), (8, 7, 4), (side - 1,) * 3):
            with self.subTest(coordinate=coordinate):
                x, y, z = coordinate
                index = brick_index(depth, x, y, z)
                bit = 16 * (z % 4) + 4 * (y % 4) + x % 4
                before = bool((original[index] >> bit) & 1)
                expected = array("Q", original)
                write_point(expected, depth, x, y, z, not before)
                changed = dag.set(root, depth, x, y, z, not before)
                self.assertNotEqual(changed, root)
                self.assert_words(dag, changed, depth, expected)
                self.assert_words(dag, root, depth, original)
                self.assertEqual(dag.set(changed, depth, x, y, z, before), root)
                nodes = dag.stats()["nodes"]
                self.assertEqual(dag.set(changed, depth, x, y, z, not before), changed)
                self.assertEqual(dag.stats()["nodes"], nodes)

    def test_shared_subtree_edit_allocates_only_one_path(self):
        depth = 3
        words = array("Q", [0xAAAAAAAAAAAAAAAA]) * (8 ** depth)
        dag = VoxelDAG()
        root = dag.from_words(words, depth)
        retained = dag.stats()["nodes"]
        self.assertEqual(dag.from_words(list(words), depth), root)
        self.assertEqual(dag.stats()["nodes"], retained)
        expected = array("Q", words)
        coordinate = (17, 9, 31)
        write_point(expected, depth, *coordinate, False)
        changed = dag.set(root, depth, *coordinate, False)
        self.assertNotEqual(changed, root)
        self.assertLessEqual(dag.stats()["nodes"] - retained, depth + 1)
        self.assert_words(dag, changed, depth, expected)
        self.assert_words(dag, root, depth, words)
        self.assertEqual(sum(a != b for a, b in zip(words, dag.to_words(changed, depth))), 1)

    def test_symbolic_full_and_empty_can_be_edited_at_maximum_depth(self):
        dag = VoxelDAG()
        depth, side = 6, 256
        point = (63, 127, 255)
        single = dag.set(0, depth, *point, True)
        hole = dag.set(1, depth, *point, False)
        self.assertEqual(dag.count(single, depth), 1)
        self.assertEqual(dag.count(hole, depth), side ** 3 - 1)
        self.assertEqual(dag.count(0, depth), 0)
        self.assertEqual(dag.count(1, depth), side ** 3)
        self.assertTrue(dag.get(single, depth, *point))
        self.assertFalse(dag.get(hole, depth, *point))
        for other in ((0, 0, 0), (62, 127, 255), (63, 126, 255), (255, 255, 255)):
            self.assertFalse(dag.get(single, depth, *other))
            self.assertTrue(dag.get(hole, depth, *other))
        self.assertLessEqual(dag.stats()["nodes"], 2 + 2 * (depth + 1))

    def test_repeated_relations_use_memoization_and_keep_exact_result(self):
        dag = VoxelDAG()
        depth, size = 3, 8 ** 3
        a = dag.from_words([0xAAAAAAAAAAAAAAAA] * size, depth)
        b = dag.from_words([0xCCCCCCCCCCCCCCCC] * size, depth)
        before = dag.stats()
        result = dag.apply("XOR", a, b, depth)
        after = dag.stats()
        self.assert_words(dag, result, depth, [0x6666666666666666] * size)
        self.assertGreater(after["apply_cache_hits"], before["apply_cache_hits"])
        self.assertLess(after["apply_visits"] - before["apply_visits"], size)
        before_repeat = dag.stats()
        self.assertEqual(dag.apply("XOR", a, b, depth), result)
        repeated = dag.stats()
        self.assertGreater(repeated["apply_cache_hits"], before_repeat["apply_cache_hits"])
        self.assertEqual(repeated["nodes"], before_repeat["nodes"])

    def test_random_data_retains_more_structure_than_repeated_bricks(self):
        depth, size = 3, 8 ** 3
        rng = random.Random(4041)
        random_words = array("Q", (rng.getrandbits(64) for _ in range(size)))
        repeated_words = array("Q", [random_words[0]]) * size
        random_dag, repeated_dag = VoxelDAG(), VoxelDAG()
        random_root = random_dag.from_words(random_words, depth)
        repeated_root = repeated_dag.from_words(repeated_words, depth)
        self.assert_words(random_dag, random_root, depth, random_words)
        self.assert_words(repeated_dag, repeated_root, depth, repeated_words)
        self.assertGreater(random_dag.stats()["nodes"], repeated_dag.stats()["nodes"])
        self.assertGreater(random_dag.stats()["retained_bytes"], repeated_dag.stats()["retained_bytes"])

    def test_memory_estimate_accounts_for_count_cache_without_new_nodes(self):
        dag = VoxelDAG()
        rng = random.Random(9007)
        root = dag.from_words([rng.getrandbits(64) for _ in range(64)], 2)
        before = dag.stats()
        dag.count(root, 2)
        after = dag.stats()
        self.assertEqual(after["nodes"], before["nodes"])
        self.assertGreater(after["count_memo_entries"], before["count_memo_entries"])
        self.assertGreater(after["retained_bytes"], before["retained_bytes"])
        self.assertIn("estimate", after["retained_bytes_kind"])

    def test_leaf_and_branch_factories_share_imported_structure(self):
        dag = VoxelDAG()
        word = 0xD5A01234FF008877
        self.assertEqual(dag.leaf(0), 0)
        self.assertEqual(dag.leaf(FULL), 1)
        self.assertEqual(dag.branch(1, [0] * 8), 0)
        self.assertEqual(dag.branch(1, [1] * 8), 1)
        leaf = dag.leaf(word)
        one = dag.branch(1, [leaf] * 8)
        two = dag.branch(2, [one] * 8)
        nodes = dag.stats()["nodes"]
        self.assertEqual(dag.from_words([word] * 64, 2), two)
        self.assertEqual(dag.stats()["nodes"], nodes)
        with self.assertRaises(ValueError):
            dag.branch(1, [leaf] * 7)
        with self.assertRaises(ValueError):
            dag.branch(2, [leaf] * 8)

    def test_gpu_wire_layout_expands_to_independent_explicit_uint64_field(self):
        dag = VoxelDAG()
        rng = random.Random(331)
        words = array("Q", (rng.getrandbits(64) for _ in range(64)))
        words[0], words[9], words[31] = 0, FULL, 0xFEDCBA9876543210
        root = dag.from_words(words, 2)
        wire = dag.export_nodes()
        self.assertIsInstance(wire, array)
        self.assertEqual(wire.typecode, "I")
        self.assertEqual(wire.itemsize, 4)
        self.assertEqual(len(wire), dag.stats()["nodes"] * 10)
        self.assertEqual(dag.stats()["wire_bytes"], len(wire) * 4)

        def decode(node, depth):
            if node in (0, 1):
                return [FULL if node else 0] * (8 ** depth)
            offset = 10 * node
            if depth == 0:
                return [wire[offset + 8] | (wire[offset + 9] << 32)]
            return [word for child in wire[offset:offset + 8]
                    for word in decode(child, depth - 1)]

        self.assertEqual(decode(root, 2), list(words))
        self.assertEqual(decode(0, 2), [0] * 64)
        self.assertEqual(decode(1, 2), [FULL] * 64)

    def test_node_budget_rejects_growth_and_preserves_existing_roots(self):
        dag = VoxelDAG(max_nodes=3)
        root = dag.from_words([0xA5], 0)
        for operation in (
            lambda: dag.from_words([0x5A], 0),
            lambda: dag.apply("XOR", root, 1, 0),
            lambda: dag.set(root, 0, 1, 0, 0, True),
        ):
            with self.assertRaises(RelationBudgetError):
                operation()
            self.assertLessEqual(dag.stats()["nodes"], 3)
            self.assert_words(dag, root, 0, [0xA5])
        empty = VoxelDAG(max_nodes=2)
        self.assertEqual(empty.from_words([0], 0), 0)
        self.assertEqual(empty.from_words([FULL], 0), 1)

    def test_invalid_depth_words_roots_coordinates_values_and_budget(self):
        dag = VoxelDAG()
        leaf = dag.from_words([0xA5], 0)
        invalid = (
            (ValueError, lambda: VoxelDAG(max_nodes=1)),
            (TypeError, lambda: VoxelDAG(max_nodes=True)),
            (TypeError, lambda: VoxelDAG(max_nodes=3.0)),
            (ValueError, lambda: dag.from_words([0], -1)),
            (ValueError, lambda: dag.from_words([0], 7)),
            (TypeError, lambda: dag.from_words([0], True)),
            (TypeError, lambda: dag.from_words([0], 1.0)),
            (ValueError, lambda: dag.from_words([0], 1)),
            (ValueError, lambda: dag.from_words([-1], 0)),
            (ValueError, lambda: dag.from_words([1 << 64], 0)),
            (TypeError, lambda: dag.from_words([True], 0)),
            (TypeError, lambda: dag.from_words([1.0], 0)),
            (ValueError, lambda: dag.count(999999, 0)),
            (TypeError, lambda: dag.count(False, 0)),
            (ValueError, lambda: dag.to_words(leaf, 1)),
            (ValueError, lambda: dag.apply("OR", 0, 1, 0)),
            (ValueError, lambda: dag.apply("AND", leaf, 0, 1)),
            (ValueError, lambda: dag.get(0, 0, -1, 0, 0)),
            (ValueError, lambda: dag.get(0, 0, 0, 4, 0)),
            (ValueError, lambda: dag.set(0, 0, 0, 0, 4, True)),
            (TypeError, lambda: dag.get(0, 0, False, 0, 0)),
            (TypeError, lambda: dag.get(0, 0, 0.0, 0, 0)),
            (ValueError, lambda: dag.set(0, 0, 0, 0, 0, 2)),
            (TypeError, lambda: dag.set(0, 0, 0, 0, 0, 1.0)),
        )
        for index, (error, operation) in enumerate(invalid):
            with self.subTest(index=index), self.assertRaises(error):
                operation()


if __name__ == "__main__":
    unittest.main()
