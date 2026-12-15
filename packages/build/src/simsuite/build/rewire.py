"""ProximityRewirer: connect free tail C and head C by distance, like Polymatic, bonding through a gentle pull in an MD run and minimization."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from ..cell import Cell, ReadableCell, Structure, Topology, derived
from ..engine import Engine, Phase, Protocol
from . import groups
from .base import Motif, Transformer
from .groups import minimum_image


@dataclass
class ProximityRewirer(Transformer, name="proximity"):
    engine: Engine
    cutoff: float = 4.0
    step: float = 0.5
    max_cutoff: float = 6.0
    max_cycles: int = 50
    min_separation: int = 30
    motifs: list[Motif] = field(default_factory=list)
    weights: list[float] = field(default_factory=list)
    threshold: float = 0.5
    k: float = 1.0
    pull_steps: int = 4000
    join_distance: float = 3.0
    bond_steps: int = 500
    hold_k: float = 2.0
    hold_steps: int = 500
    pull_temp: float = 300.0
    min_contact: float = 1.8
    maxiter: int = 500
    seed: int = 0

    def apply(self, cell: Cell, workdir: Path) -> Cell:
        """Cycles up to the target number of chains or max_cycles. If single pairs fail, repeat once with the successful pairs only.
        If only the p_r draw rejects all pairs, draw again, cutoff grows only when no eligible pair is left."""
        rng, cutoff, locked = np.random.default_rng(self.seed), self.cutoff, set()
        for cycle in range(self.max_cycles):
            if len(np.unique(cell.molecule_ids)) <= cell.meta.spec["chains"]:
                break
            pairs = self.candidates(cell, cutoff, locked, rng)
            if not pairs:
                if self.eligible(cell, cutoff, locked):
                    continue
                if cutoff >= self.max_cutoff:
                    break
                cutoff = min(cutoff + self.step, self.max_cutoff)
                continue
            seed, folder = int(rng.integers(2**31)), Path(workdir) / f"cycle_{cycle:03d}"
            out, failed = self.attempt(cell, pairs, seed, folder)
            if failed and len(failed) < len(pairs):
                out, again = self.attempt(cell, [p for p in pairs if p not in failed], seed, folder.with_name(folder.name + "_retry"))
                failed += again
            unit = cell.topology.monomer_ids
            locked |= {(int(unit[t]), int(unit[h])) for t, h in failed}
            cell = out or cell
        return cell

    def attempt(self, cell: Cell, pairs: list[tuple[int, int]], seed: int, workdir: Path) -> tuple[Cell | None, list[tuple[int, int]]]:
        """Pull to join_distance with the capping H in place (no radicals), then bond, pull briefly to 1.54 Å, hold with hold_k,
        minimize without pull and check. Returns the cell or None and the failed pairs
        (all of them if an old bond breaks or atoms come too close)."""
        capped = [(t, h, length(cell, (t, h))) for t, h in pairs]
        near = self.engine.run(cell, Protocol((Phase("nvt", steps=self.pull_steps, temp=self.pull_temp, seed=seed, restraints=capped,
                                                     k=self.k, r0=self.join_distance),)), workdir / "pull")
        trial, bonds = connect(near, pairs)
        close = [(i, j, length(trial, (i, j))) for i, j in bonds]
        protocol = Protocol((Phase("nvt", steps=self.bond_steps, temp=self.pull_temp, restraints=close, k=self.k),
                             Phase("nvt", steps=self.hold_steps, temp=self.pull_temp, restraints=bonds, k=self.hold_k),
                             Phase("minimize", maxiter=self.maxiter)))
        out = self.engine.run(trial, protocol, workdir / "bond")
        failed = [p for p, b in zip(pairs, bonds) if length(out, b) > 1.8]
        if failed:
            return None, failed
        if max(length(out, b) for b in out.topology.bonds.tolist()) > 2.0 or len(contacts(out, self.min_contact)):
            return None, list(pairs)
        return out, []

    def candidates(self, cell: ReadableCell, cutoff: float, locked: set, rng: np.random.Generator) -> list[tuple[int, int]]:
        """Draw eligible pairs by p_r at the junction, per molecule at most one new bond per cycle."""
        mol, unit, signs, used, chosen = cell.molecule_ids, cell.topology.monomer_ids, groups.stereo(cell, ends=True), set(), []
        for tail, head in self.eligible(cell, cutoff, locked):
            ma, mb = mol[tail], mol[head]
            racemo = signs[unit[tail]] != signs[unit[head]]
            if ma not in used and mb not in used and rng.random() < (cell.meta.spec["p_r"] if racemo else 1 - cell.meta.spec["p_r"]):
                used |= {ma, mb}
                chosen.append((tail, head))
        return chosen

    def eligible(self, cell: ReadableCell, cutoff: float, locked: set) -> list[tuple[int, int]]:
        """Pairs (tail C, head C) of different molecules below cutoff, not locked, without a too close zipper pair, shortest first."""
        s, t = cell.structure, cell.topology
        heads, tails = groups.ends(cell)
        if not len(heads) or not len(tails):
            return []
        d = np.linalg.norm(minimum_image(s.positions[heads][None] - s.positions[tails][:, None], s.box), axis=2)
        mol, unit, zipped = cell.molecule_ids, t.monomer_ids, self.zipper_pairs(cell)
        size = {m: len(np.unique(unit[mol == m])) for m in np.unique(mol)}
        pairs = [(int(tails[a]), int(heads[b])) for a, b in sorted(zip(*np.nonzero(d < cutoff)), key=lambda ab: d[ab])]
        return [(tl, hd) for tl, hd in pairs if mol[tl] != mol[hd] and (int(unit[tl]), int(unit[hd])) not in locked
                and not self.too_close(cell, zipped, mol[tl], mol[hd], size[mol[tl]])]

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


def contacts(cell: ReadableCell, limit: float) -> np.ndarray:
    """(P, 2) atom pairs closer than limit that are bonded neither directly nor through one atom (H2, H transfer, overlap)."""
    pos, n = cell.structure.positions, len(cell.structure.elements)
    near = np.zeros((n, n), dtype=bool)
    near[tuple(cell.topology.bonds.T)] = near[tuple(cell.topology.bonds.T[::-1])] = True
    near |= (near.astype(int) @ near.astype(int)) > 0
    d = np.linalg.norm(minimum_image(pos[None] - pos[:, None], cell.structure.box), axis=2)
    i, j = np.nonzero(np.triu((d < limit) & ~near, 1))
    return np.column_stack([i, j])


def length(cell: ReadableCell, bond: tuple[int, int]) -> float:
    i, j = bond
    return float(np.linalg.norm(minimum_image(cell.structure.positions[j] - cell.structure.positions[i], cell.structure.box)))


def connect(cell: Cell, pairs: list[tuple[int, int]]) -> tuple[Cell, list[tuple[int, int]]]:
    """Per pair remove the capping H of the tail C and the H of the head C closest to the partner, add the bond (order 1).
    image_flags are recomputed along the bonds, otherwise a chain joined across the periodic boundary falls apart on unwrapping."""
    s, t, nb = cell.structure, cell.topology, groups.neighbors(cell)
    hydrogens = {i: [j for j, _ in nb[i] if s.elements[j] == "H"] for pair in pairs for i in pair}
    remove = [hydrogens[tail][0] for tail, _ in pairs]
    remove += [min(hydrogens[head], key=lambda h: length(cell, (tail, h))) for tail, head in pairs]
    keep = np.setdiff1d(np.arange(len(s.elements)), remove)
    new = -np.ones(len(s.elements), dtype=np.int64)
    new[keep] = np.arange(len(keep))
    rows = np.isin(t.bonds, keep).all(1)
    bonds = [(int(new[a]), int(new[b])) for a, b in pairs]
    all_bonds = np.vstack([new[t.bonds[rows]], np.array(bonds, dtype=np.int64).reshape(-1, 2)])
    orders = np.concatenate([t.bond_orders[rows], np.ones(len(bonds))])
    probe = Cell(Structure(positions=s.positions[keep], elements=s.elements[keep], box=s.box, origin=s.origin, pbc=s.pbc),
                 Topology(bonds=all_bonds, bond_orders=orders), None, None)
    images = np.rint((derived.unwrap(probe) - s.positions[keep]) @ np.linalg.inv(s.box)).astype(np.int32)
    with cell.edit() as draft:
        for name in ("positions", "elements", "velocities"):
            if getattr(s, name) is not None:
                setattr(draft.structure, name, getattr(s, name)[keep])
        draft.structure.image_flags = images
        draft.topology.bonds, draft.topology.bond_orders = all_bonds, orders
        for name in ("formal_charges", "monomer_ids", "head_tail"):
            if getattr(t, name) is not None:
                setattr(draft.topology, name, getattr(t, name)[keep])
    return draft.cell, bonds
