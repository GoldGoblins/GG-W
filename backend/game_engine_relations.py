"""Exact shared voxel relations, independent of presentation and GPU APIs.

A leaf is a 4 x 4 x 4 bit brick. Eight children form the next level, in
Morton order (x bit first, then y, then z). Equal leaves and equal subtrees
share one node, with exact dictionary-key equality after hashing. Node 0
and node 1 denote an empty or full region at every supported depth.

This is lossless structural sharing, not extra physical memory or a claim
of faster general computation. Node allocation is bounded; a failed build
may retain already interned, valid nodes. Drop the arena to release them.
"""
from __future__ import annotations

from array import array
import operator
import sys
from typing import Any


FULL_WORD = (1 << 64) - 1
MAX_DEPTH = 6
_EMPTY_CHILDREN = (0,) * 8
_FULL_CHILDREN = (1,) * 8


class RelationBudgetError(RuntimeError):
    """The explicitly configured node arena cannot admit another node."""


def _integer(value: Any, name: str) -> int:
    if isinstance(value, bool):
        raise TypeError(f'{name} must be an integer, not bool')
    try:
        return operator.index(value)
    except TypeError as exc:
        raise TypeError(f'{name} must be an exact integer') from exc


def _depth(value: Any) -> int:
    value = _integer(value, 'depth')
    if not 0 <= value <= MAX_DEPTH:
        raise ValueError(f'depth must be in 0..{MAX_DEPTH}')
    return value


def _word(value: Any) -> int:
    value = _integer(value, 'word')
    if not 0 <= value <= FULL_WORD:
        raise ValueError('word must be an unsigned 64-bit integer')
    return value


class VoxelDAG:
    """Canonical arena for exact binary voxel volumes up to 256 cubed.

    At depth d the side length is 4 * 2**d. Public node IDs belong to this
    arena; nonconstant nodes are valid only at their declared depth. Caches
    retain exact immutable results and are included in memory accounting.
    """

    def __init__(self, max_nodes: int = 750_000) -> None:
        max_nodes = _integer(max_nodes, 'max_nodes')
        if max_nodes < 2:
            raise ValueError('max_nodes must include the two constants')
        self.max_nodes = max_nodes
        # A branch entry is also its exact intern key: (depth, c0, ..., c7).
        self._nodes: list[int | tuple[int, ...]] = [0, FULL_WORD]
        self._leaf_index: dict[int, int] = {}
        self._branch_index: dict[tuple[int, ...], int] = {}
        self._apply_memo: dict[tuple[str, int, int, int], int] = {}
        self._count_memo: dict[int, int] = {}
        self._apply_visits = 0
        self._apply_cache_hits = 0
        self._apply_identity_hits = 0
        self._count_visits = 0
        self._count_cache_hits = 0
        self._intern_hits = 0

    def _root(self, root: Any, depth: int) -> int:
        root = _integer(root, 'root')
        if not 0 <= root < len(self._nodes):
            raise ValueError('node ID is outside this arena')
        if root > 1:
            entry = self._nodes[root]
            if isinstance(entry, int):
                if depth != 0:
                    raise ValueError('leaf node used at nonleaf depth')
            elif entry[0] != depth:
                raise ValueError('branch node used at a different depth')
        return root

    def _admit(self, entry: int | tuple[int, ...]) -> int:
        if len(self._nodes) >= self.max_nodes:
            raise RelationBudgetError(
                f'voxel DAG node budget exhausted: {len(self._nodes)} '
                f'of {self.max_nodes} nodes (including constants)'
            )
        result = len(self._nodes)
        self._nodes.append(entry)
        return result

    def _leaf(self, word: int) -> int:
        if word == 0:
            return 0
        if word == FULL_WORD:
            return 1
        found = self._leaf_index.get(word)
        if found is not None:
            self._intern_hits += 1
            return found
        result = self._admit(word)
        self._leaf_index[word] = result
        return result

    def leaf(self, word: int) -> int:
        """Intern one exact 64-bit brick; empty/full use IDs 0/1."""
        return self._leaf(_word(word))

    def _branch(self, depth: int, children: tuple[int, ...]) -> int:
        if children == _EMPTY_CHILDREN:
            return 0
        if children == _FULL_CHILDREN:
            return 1
        key = (depth, *children)
        found = self._branch_index.get(key)
        if found is not None:
            self._intern_hits += 1
            return found
        result = self._admit(key)
        self._branch_index[key] = result
        return result

    def branch(self, depth: int, children) -> int:
        """Intern eight same-depth children without expanding their voxels."""
        depth = _depth(depth)
        if depth == 0:
            raise ValueError('a branch requires depth in 1..6')
        if len(children) != 8:
            raise ValueError('a branch requires exactly eight children')
        checked = tuple(self._root(child, depth - 1) for child in children)
        return self._branch(depth, checked)

    def _children(self, root: int) -> tuple[int, ...]:
        if root == 0:
            return _EMPTY_CHILDREN
        if root == 1:
            return _FULL_CHILDREN
        return self._nodes[root][1:]

    def from_words(self, words, depth: int) -> int:
        """Import exactly 8**depth uint64 bricks in Morton brick order.

        Local bit index within each brick is z*16 + y*4 + x. Inputs are
        validated as exact integers, without rounding or masking overflow.
        """
        depth = _depth(depth)
        expected = 1 << (3 * depth)
        if len(words) != expected:
            raise ValueError(f'expected {expected} uint64 brick words')
        level = [self._leaf(_word(word)) for word in words]
        for current_depth in range(1, depth + 1):
            level = [self._branch(current_depth, tuple(level[i:i + 8]))
                     for i in range(0, len(level), 8)]
        return level[0]

    def to_words(self, root: int, depth: int) -> array:
        """Materialize the requested full brick stream, not just unique leaves."""
        depth = _depth(depth)
        root = self._root(root, depth)
        result = array('Q')

        def append(node: int, level: int) -> None:
            if node <= 1:
                result.extend(array('Q', [FULL_WORD if node else 0]) * (1 << (3 * level)))
            elif level == 0:
                result.append(self._nodes[node])
            else:
                for child in self._children(node):
                    append(child, level - 1)

        append(root, depth)
        return result

    def apply(self, op: str, a: int, b: int, depth: int) -> int:
        """Apply AND or XOR directly to shared, aligned substructures."""
        if not isinstance(op, str):
            raise TypeError('op must be AND or XOR')
        if op not in ('AND', 'XOR'):
            raise ValueError('op must be AND or XOR')
        depth = _depth(depth)
        return self._apply(op, self._root(a, depth), self._root(b, depth), depth)

    def _apply(self, op: str, a: int, b: int, depth: int) -> int:
        self._apply_visits += 1
        if a > b:
            a, b = b, a
        if op == 'AND':
            if a == 0 or a == b:
                self._apply_identity_hits += 1
                return a
            if a == 1:
                self._apply_identity_hits += 1
                return b
        else:
            if a == b:
                self._apply_identity_hits += 1
                return 0
            if a == 0:
                self._apply_identity_hits += 1
                return b
        key = (op, depth, a, b)
        cached = self._apply_memo.get(key)
        if cached is not None:
            self._apply_cache_hits += 1
            return cached
        if depth == 0:
            x, y = self._nodes[a], self._nodes[b]
            result = self._leaf(x & y if op == 'AND' else x ^ y)
        else:
            children = tuple(self._apply(op, x, y, depth - 1)
                             for x, y in zip(self._children(a), self._children(b)))
            result = self._branch(depth, children)
        self._apply_memo[key] = result
        return result

    def count(self, root: int, depth: int) -> int:
        """Count occupied positions, respecting every repeated occurrence."""
        depth = _depth(depth)
        return self._count(self._root(root, depth), depth)

    def _count(self, root: int, depth: int) -> int:
        self._count_visits += 1
        if root <= 1:
            return (64 << (3 * depth)) if root else 0
        cached = self._count_memo.get(root)
        if cached is not None:
            self._count_cache_hits += 1
            return cached
        if depth == 0:
            result = self._nodes[root].bit_count()
        else:
            result = sum(self._count(child, depth - 1) for child in self._children(root))
        self._count_memo[root] = result
        return result

    def _position(self, depth: int, x: Any, y: Any, z: Any) -> tuple[int, int, int]:
        side = 4 << depth
        values = tuple(_integer(value, name) for value, name in ((x, 'x'), (y, 'y'), (z, 'z')))
        if any(value < 0 or value >= side for value in values):
            raise ValueError(f'coordinates must be in 0..{side - 1}')
        return values

    @staticmethod
    def _octant(depth: int, x: int, y: int, z: int) -> int:
        bit = depth + 1
        return ((x >> bit) & 1) | (((y >> bit) & 1) << 1) | (((z >> bit) & 1) << 2)

    def get(self, root: int, depth: int, x: int, y: int, z: int) -> int:
        """Read one position by traversing only its hierarchy path."""
        depth = _depth(depth)
        root = self._root(root, depth)
        x, y, z = self._position(depth, x, y, z)
        while depth and root > 1:
            root = self._children(root)[self._octant(depth, x, y, z)]
            depth -= 1
        if root <= 1:
            return root
        bit = ((z & 3) << 4) | ((y & 3) << 2) | (x & 3)
        return (self._nodes[root] >> bit) & 1

    def set(self, root: int, depth: int, x: int, y: int, z: int, value: int | bool) -> int:
        """Return a new root, detaching only the modified hierarchy path."""
        depth = _depth(depth)
        root = self._root(root, depth)
        x, y, z = self._position(depth, x, y, z)
        value = int(value) if isinstance(value, bool) else _integer(value, 'value')
        if value not in (0, 1):
            raise ValueError('value must be 0, 1, False, or True')

        def replace(node: int, level: int) -> int:
            if node <= 1 and node == value:
                return node
            if level == 0:
                bit = ((z & 3) << 4) | ((y & 3) << 2) | (x & 3)
                old_word = self._nodes[node]
                new_word = (old_word | (1 << bit)) if value else (old_word & ~(1 << bit))
                return node if new_word == old_word else self._leaf(new_word)
            octant = self._octant(level, x, y, z)
            children = self._children(node)
            child = replace(children[octant], level - 1)
            if child == children[octant]:
                return node
            changed = list(children)
            changed[octant] = child
            return self._branch(level, tuple(changed))

        return replace(root, depth)

    def export_nodes(self) -> array:
        """Export 10 native uint32s/node: eight children, leaf low, leaf high.

        IDs 0/1 must be recognized as constants at every depth. Leaves have
        zero child fields; branches have zero leaf fields. Root/depth and
        byte order are transport metadata, not part of this node payload.
        """
        if len(self._nodes) > (1 << 32):
            raise ValueError('node IDs do not fit the uint32 export format')
        result = array('I')
        if result.itemsize != 4:
            raise RuntimeError('this platform does not provide array uint32')
        for entry in self._nodes:
            if isinstance(entry, int):
                result.extend((0, 0, 0, 0, 0, 0, 0, 0, entry & 0xffffffff, entry >> 32))
            else:
                result.extend((*entry[1:], 0, 0))
        return result

    def retained_bytes(self) -> int:
        """Recursive sys.getsizeof estimate, including indexes and memo tables.

        Shared Python objects are counted once. This includes the arena's
        instance and __dict__, not allocator fragmentation, transient export
        buffers, recursion stacks, GPU buffers, or process peak memory.
        """
        seen: set[int] = set()
        pending: list[Any] = [self]
        total = 0
        while pending:
            value = pending.pop()
            identity = id(value)
            if identity in seen:
                continue
            seen.add(identity)
            total += sys.getsizeof(value)
            if value is self:
                pending.append(self.__dict__)
            elif isinstance(value, dict):
                pending.extend(value.keys())
                pending.extend(value.values())
            elif isinstance(value, (list, tuple, set, frozenset)):
                pending.extend(value)
        return total

    def stats(self) -> dict[str, Any]:
        """Return scope-labelled arena, cache, visit and memory measurements."""
        leaf_nodes = len(self._leaf_index)
        branch_nodes = len(self._branch_index)
        apply_entries, count_entries = len(self._apply_memo), len(self._count_memo)
        return {
            'nodes': len(self._nodes),
            'max_nodes': self.max_nodes,
            'constant_nodes': 2,
            'leaf_nodes': leaf_nodes,
            'branch_nodes': branch_nodes,
            'intern_entries': leaf_nodes + branch_nodes,
            'apply_memo_entries': apply_entries,
            'count_memo_entries': count_entries,
            'memo_entries': apply_entries + count_entries,
            'visits': self._apply_visits + self._count_visits,
            'cache_hits': self._apply_cache_hits + self._count_cache_hits,
            'apply_visits': self._apply_visits,
            'apply_cache_hits': self._apply_cache_hits,
            'apply_identity_hits': self._apply_identity_hits,
            'count_visits': self._count_visits,
            'count_cache_hits': self._count_cache_hits,
            'intern_hits': self._intern_hits,
            'retained_bytes': self.retained_bytes(),
            'retained_bytes_kind': 'recursive_sys_getsizeof_estimate_not_process_peak',
            'wire_bytes': len(self._nodes) * 40,
            'wire_bytes_kind': 'export_nodes_u32x10_payload_only',
            'wire_bytes_excludes': 'root IDs, depths, byte-order metadata and transport',
        }
