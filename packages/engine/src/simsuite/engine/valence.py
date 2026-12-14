"""Charge and unpaired electrons from the topology, for charge and spin of UMA."""
from __future__ import annotations

import numpy as np

from ..cell import ReadableCell

VALENCE = {"H": 1, "C": 4, "N": 3, "O": 2, "S": 2, "F": 1, "Cl": 1, "Br": 1, "I": 1}


def charge(cell: ReadableCell) -> int:
    t = cell.topology
    return int(t.formal_charges.sum()) if t is not None and t.formal_charges is not None else 0


def unpaired(cell: ReadableCell) -> int:
    """Sum over neutral atoms of standard valence minus bond orders, charged atoms count as closed shell."""
    el, t = cell.structure.elements, cell.topology
    order = np.zeros(len(el))
    if t is not None:
        np.add.at(order, t.bonds.ravel(), np.repeat(t.bond_orders, 2))
    neutral = np.ones(len(el), dtype=bool) if t is None or t.formal_charges is None else t.formal_charges == 0
    free = np.array([VALENCE[e] for e in el]) - np.rint(order)
    return int(free[neutral & (free > 0)].sum())


def multiplicity(cell: ReadableCell) -> int:
    """An even number of unpaired electrons gives a singlet so that radical ends can bond, an odd number a doublet."""
    return 1 + unpaired(cell) % 2
