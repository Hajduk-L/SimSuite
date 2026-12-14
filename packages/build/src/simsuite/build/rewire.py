"""ProximityRewirer: connect free tail C and head C by distance, like Polymatic, bonding through pulling and minimization of the engine."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from ..cell import Cell, ReadableCell
from ..engine import Engine, Phase, Protocol
from . import groups
from .base import Motif, Transformer
from .groups import minimum_image


@dataclass
class ProximityRewirer(Transformer, name="proximity"):
    engine: Engine
    cutoff: float = 4.0
    step: float = 0.5
    max_cutoff: float = 8.0
    max_cycles: int = 50
    min_separation: int = 30
    motifs: list[Motif] = field(default_factory=list)
    weights: list[float] = field(default_factory=list)
    threshold: float = 0.5
    k: float = 5.0
    maxiter: int = 500
    seed: int = 0

    def apply(self, cell: Cell, workdir: Path) -> Cell:
        """Cycles up to the target number of chains or max_cycles, failed cycles do not count, their pairs are blocked."""
        rng, cutoff, locked = np.random.default_rng(self.seed), self.cutoff, set()
        for cycle in range(self.max_cycles):
            if len(np.unique(cell.molecule_ids)) <= cell.meta.spec["chains"]:
                break
            pairs = self.candidates(cell, cutoff, locked, rng)
            if not pairs:
                if cutoff >= self.max_cutoff:
                    break
                cutoff = min(cutoff + self.step, self.max_cutoff)
                continue
            trial, bonds = connect(cell, pairs)
            protocol = Protocol((Phase("minimize", restraints=bonds, k=self.k, maxiter=self.maxiter), Phase("minimize", maxiter=self.maxiter)))
            out = self.engine.run(trial, protocol, Path(workdir) / f"cycle_{cycle:03d}")
            failed = [p for p, b in zip(pairs, bonds) if length(out, b) > 1.8]
            if failed or max(length(out, b) for b in out.topology.bonds.tolist()) > 2.0:
                unit = cell.topology.monomer_ids
                locked |= {(int(unit[t]), int(unit[h])) for t, h in (failed or pairs)}
                continue
            cell = out
        return cell

    def candidates(self, cell: ReadableCell, cutoff: float, locked: set, rng: np.random.Generator) -> list[tuple[int, int]]:
        """Pairs (tail C, head C) below cutoff, shortest first, per molecule at most one new bond per cycle."""
        spec, s, t = cell.meta.spec, cell.structure, cell.topology
        heads, tails = groups.ends(cell)
        if not len(heads) or not len(tails):
            return []
        d = np.linalg.norm(minimum_image(s.positions[heads][None] - s.positions[tails][:, None], s.box), axis=2)
        mol, unit, signs = cell.molecule_ids, t.monomer_ids, groups.stereo(cell, ends=True)
        size = {m: len(np.unique(unit[mol == m])) for m in np.unique(mol)}
        zipped, used, chosen = self.zipper_pairs(cell), set(), []
        for a, b in sorted(zip(*np.nonzero(d < cutoff)), key=lambda ab: d[ab]):
            tail, head = int(tails[a]), int(heads[b])
            ma, mb = mol[tail], mol[head]
            if ma == mb or ma in used or mb in used or (int(unit[tail]), int(unit[head])) in locked or size[ma] + size[mb] > spec["units"]:
                continue
            if self.too_close(cell, zipped, ma, mb, size[ma]):
                continue
            racemo = signs[unit[tail]] != signs[unit[head]]
            if rng.random() < (spec["p_r"] if racemo else 1 - spec["p_r"]):
                used |= {ma, mb}
                chosen.append((tail, head))
        return chosen

    def zipper_pairs(self, cell: ReadableCell) -> np.ndarray:
        """(P, 2) ester pairs of different molecules with weighted Motif score above threshold, empty without motifs."""
        if not self.motifs:
            return np.zeros((0, 2), dtype=np.int64)
        frame = groups.frame(cell)
        mol = cell.molecule_ids[frame.esters[:, 0]]
        e = np.arange(len(frame.esters))
        pairs = np.array(np.meshgrid(e, e)).reshape(2, -1).T
        pairs = pairs[mol[pairs[:, 0]] != mol[pairs[:, 1]]]
        score = sum(w * np.maximum(m.score(frame, pairs), m.score(frame, pairs[:, ::-1])) for m, w in zip(self.motifs, self.weights))
        return pairs[np.asarray(score) > self.threshold]

    def too_close(self, cell: ReadableCell, zipped: np.ndarray, ma: int, mb: int, length_a: int) -> bool:
        """Tail of a to head of b: zipper pair (i in a, j in b) is then length_a - pos_i + pos_j units apart."""
        if not len(zipped):
            return False
        carbon = groups.esters(cell)[:, 0]
        mol, pos = cell.molecule_ids[carbon], groups.chain_position(cell)[carbon]
        hit = zipped[(mol[zipped[:, 0]] == ma) & (mol[zipped[:, 1]] == mb)]
        return bool(len(hit)) and int((length_a - pos[hit[:, 0]] + pos[hit[:, 1]]).min()) < self.min_separation


def length(cell: ReadableCell, bond: tuple[int, int]) -> float:
    i, j = bond
    return float(np.linalg.norm(minimum_image(cell.structure.positions[j] - cell.structure.positions[i], cell.structure.box)))


def connect(cell: Cell, pairs: list[tuple[int, int]]) -> tuple[Cell, list[tuple[int, int]]]:
    """Per pair remove the capping H of the tail C and the H of the head C closest to the partner, add the bond (order 1)."""
    s, t, nb = cell.structure, cell.topology, groups.neighbors(cell)
    hydrogens = {i: [j for j, _ in nb[i] if s.elements[j] == "H"] for pair in pairs for i in pair}
    remove = [hydrogens[tail][0] for tail, _ in pairs]
    remove += [min(hydrogens[head], key=lambda h: length(cell, (tail, h))) for tail, head in pairs]
    keep = np.setdiff1d(np.arange(len(s.elements)), remove)
    new = -np.ones(len(s.elements), dtype=np.int64)
    new[keep] = np.arange(len(keep))
    rows = np.isin(t.bonds, keep).all(1)
    bonds = [(int(new[a]), int(new[b])) for a, b in pairs]
    with cell.edit() as draft:
        for name in ("positions", "elements", "velocities", "image_flags"):
            if getattr(s, name) is not None:
                setattr(draft.structure, name, getattr(s, name)[keep])
        draft.topology.bonds = np.vstack([new[t.bonds[rows]], np.array(bonds, dtype=np.int64).reshape(-1, 2)])
        draft.topology.bond_orders = np.concatenate([t.bond_orders[rows], np.ones(len(bonds))])
        for name in ("formal_charges", "monomer_ids", "head_tail"):
            if getattr(t, name) is not None:
                setattr(draft.topology, name, getattr(t, name)[keep])
    return draft.cell, bonds
