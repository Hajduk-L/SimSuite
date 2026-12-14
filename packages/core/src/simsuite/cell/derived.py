"""Derived attributes: computed from stored fields, never stored."""
from __future__ import annotations

from collections import defaultdict
from itertools import combinations
from typing import TYPE_CHECKING

import numpy as np
from ase.data import atomic_masses, atomic_numbers
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import breadth_first_order, connected_components

if TYPE_CHECKING:
    from .cell import ReadableCell
    from .model import Structure, Topology


def masses(s: Structure) -> np.ndarray:
    return atomic_masses[[atomic_numbers[e] for e in s.elements]]


def _neighbors(bonds: np.ndarray) -> dict[int, list[int]]:
    adj: dict[int, list[int]] = defaultdict(list)
    for i, j in bonds.tolist():
        adj[i].append(j)
        adj[j].append(i)
    return adj


def angles(t: Topology) -> np.ndarray:
    adj = _neighbors(t.bonds)
    rows = [(i, j, k) for j, nb in sorted(adj.items()) for i, k in combinations(sorted(nb), 2)]
    return np.array(rows, dtype=np.int64).reshape(-1, 3)


def dihedrals(t: Topology) -> np.ndarray:
    adj = _neighbors(t.bonds)
    rows = [(i, j, k, l) for j, k in t.bonds.tolist() for i in adj[j] if i != k for l in adj[k] if l not in (i, j)]
    return np.array(rows, dtype=np.int64).reshape(-1, 4)


def _graph(n: int, bonds: np.ndarray) -> coo_matrix:
    return coo_matrix((np.ones(len(bonds)), (bonds[:, 0], bonds[:, 1])), shape=(n, n))


def molecule_ids(c: ReadableCell) -> np.ndarray:
    n = len(c.structure.positions)
    if c.topology is None:
        return np.arange(n, dtype=np.int64)
    return connected_components(_graph(n, c.topology.bonds), directed=False)[1].astype(np.int64)


def unwrap(c: ReadableCell) -> np.ndarray:
    """Exact with image_flags, otherwise minimum image along the bonds, unchanged without topology."""
    s = c.structure
    if s.image_flags is not None:
        return s.positions + s.image_flags @ s.box
    if c.topology is None:
        return s.positions.copy()
    n = len(s.positions)
    roots = np.unique(molecule_ids(c), return_index=True)[1]
    links = np.vstack([c.topology.bonds, np.column_stack([np.full(len(roots), n), roots])])
    order, pred = breadth_first_order(_graph(n + 1, links), n, directed=False)
    frac = s.positions @ np.linalg.inv(s.box)
    jump = np.zeros((n + 1, 3))
    jump[:n] = np.rint(frac[np.where(pred[:n] < n, pred[:n], np.arange(n))] - frac) * s.pbc
    images = np.zeros((n + 1, 3))
    for atom in order[1:]:
        images[atom] = images[pred[atom]] + jump[atom]
    return s.positions + images[:n] @ s.box
