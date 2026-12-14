"""Chemical groups from the topology: esters, stereo signs and frame for the motifs."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

import numpy as np
from ase.data import atomic_numbers

from ..cell import ReadableCell


@dataclass(frozen=True)
class Frame:
    positions: np.ndarray
    box: np.ndarray
    esters: np.ndarray
    following: np.ndarray


def minimum_image(d: np.ndarray, box: np.ndarray) -> np.ndarray:
    """Distance vectors in the minimum image, periodic in all directions."""
    return d - np.rint(d @ np.linalg.inv(box)) @ box


def unit(v: np.ndarray) -> np.ndarray:
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def outward(positions: np.ndarray, esters: np.ndarray, box: np.ndarray) -> np.ndarray:
    """(E, 3) outward direction: bisector from the carbonyl C to its two O, points away from the backbone."""
    c = positions[esters[:, 0]]
    return unit(unit(minimum_image(positions[esters[:, 1]] - c, box)) + unit(minimum_image(positions[esters[:, 2]] - c, box)))


def neighbors(cell: ReadableCell) -> dict[int, list[tuple[int, float]]]:
    nb: dict[int, list[tuple[int, float]]] = defaultdict(list)
    for (i, j), order in zip(cell.topology.bonds.tolist(), cell.topology.bond_orders.tolist()):
        nb[i].append((j, order))
        nb[j].append((i, order))
    return nb


def esters(cell: ReadableCell) -> np.ndarray:
    """(E, 4): C=O carbon, C=O oxygen, ester O, methyl C, sorted by the carbon."""
    el, nb, rows = cell.structure.elements, neighbors(cell), []
    for c in np.flatnonzero(el == "C").tolist():
        double = [j for j, o in nb[c] if el[j] == "O" and o == 2]
        for o in (j for j, order in nb[c] if el[j] == "O" and order == 1):
            rows += [(c, double[0], o, m) for m, _ in nb[o] if m != c and el[m] == "C" and len(double) == 1]
    return np.array(rows, dtype=np.int64).reshape(-1, 4)


def links(cell: ReadableCell) -> dict[int, int]:
    """Following unit per unit: the tail C of the unit is bonded to the head C of another one."""
    t = cell.topology
    unit, role = t.monomer_ids, t.head_tail
    return {int(unit[i]): int(unit[j]) for a, b in t.bonds.tolist() for i, j in ((a, b), (b, a)) if role[i] == 2 and role[j] == 1 and unit[i] != unit[j]}


def ends(cell: ReadableCell) -> tuple[np.ndarray, np.ndarray]:
    """Free head C (unit without predecessor) and free tail C (unit without successor)."""
    nxt, unit, role = links(cell), cell.topology.monomer_ids, cell.topology.head_tail
    heads = np.array([i for i in np.flatnonzero(role == 1) if unit[i] not in nxt.values()], dtype=np.int64)
    tails = np.array([i for i in np.flatnonzero(role == 2) if unit[i] not in nxt], dtype=np.int64)
    return heads, tails


def chain_position(cell: ReadableCell) -> np.ndarray:
    """(N,) index of the unit of each atom along its chain, counted from the free head."""
    nxt, unit = links(cell), cell.topology.monomer_ids
    position: dict[int, int] = {}
    for start in set(unit.tolist()) - set(nxt.values()):
        u, k = start, 0
        while u is not None:
            position[u], u, k = k, nxt.get(u), k + 1
    return np.array([position[u] for u in unit.tolist()], dtype=np.int64)


def stereo(cell: ReadableCell, ends: bool = False) -> np.ndarray:
    """Sign of det[P - T, N - T, E - T] per unit, 0 without stereocenter (head without predecessor), with ends also there."""
    t, pos, nb = cell.topology, cell.structure.positions, neighbors(cell)
    z = np.array([atomic_numbers[e] for e in cell.structure.elements])
    unit, role = t.monomer_ids, t.head_tail
    signs = np.zeros(unit.max() + 1, dtype=np.int64)
    for tail in np.flatnonzero(role == 2).tolist():
        around = [j for j, _ in nb[tail]]
        head = next(j for j in around if role[j] == 1 and unit[j] == unit[tail])
        if not ends and not any(role[j] == 2 and unit[j] != unit[head] for j, _ in nb[head]):
            continue
        after = next(j for j in around if j != head and (role[j] == 1 or z[j] == 1))
        side = max((j for j in around if j not in (head, after)), key=lambda j: (z[j], sum(z[k] > 1 for k, _ in nb[j])))
        signs[unit[tail]] = np.sign(np.linalg.det(minimum_image(pos[[head, after, side]] - pos[tail], cell.structure.box)))
    return signs


def frame(cell: ReadableCell) -> Frame:
    """Frame with following ester: the ester of the unit whose head is attached to the tail of the own unit."""
    e, unit, nxt = esters(cell), cell.topology.monomer_ids, links(cell)
    of_unit = {u: k for k, u in enumerate(unit[e[:, 0]].tolist())}
    following = np.array([of_unit.get(nxt.get(u), -1) for u in unit[e[:, 0]].tolist()], dtype=np.int64)
    return Frame(cell.structure.positions, cell.structure.box, e, following)
