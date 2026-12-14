"""BiasedPacker: Monte Carlo packing, placements drawn with weight exp(bias * S), bias = 0 is a random packing."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from ..cell import Cell, Structure, Topology
from . import groups
from .base import Generator, Motif, new_cell
from .groups import Frame
from .spec import PolymerSpec

GRAM_PER_CM3 = 0.602214076  # g/mol per Å³


@dataclass
class BiasedPacker(Generator, name="biased"):
    motifs: list[Motif] = field(default_factory=list)
    weights: list[float] = field(default_factory=list)
    bias: float = 1.0
    trials: int = 200
    min_distance: float = 2.0
    initial_density: float = 0.3
    directed: float = 0.5

    def generate(self, spec: PolymerSpec, fragments: list[Cell], seed: int) -> Cell:
        if len(self.weights) != len(self.motifs):
            raise ValueError("BiasedPacker: one weight per Motif")
        rng = np.random.default_rng(seed)
        mass = sum(float(f.structure.masses.sum()) for f in fragments)
        edge = (mass / (self.initial_density * GRAM_PER_CM3)) ** (1 / 3)
        box = np.eye(3) * edge
        frame = Frame(np.zeros((0, 3)), box, np.zeros((0, 4), dtype=np.int64), np.zeros(0, dtype=np.int64))
        for k, f in enumerate(fragments):
            local, own = f.unwrapped - f.unwrapped.mean(0), groups.frame(f)
            trials = [self.propose(frame, local, own, rng, edge) for _ in range(self.trials)]
            if len(frame.positions):
                tree = cKDTree(np.mod(frame.positions, edge), boxsize=edge)
                trials = [x for x in trials if np.isinf(tree.query(np.mod(x, edge), distance_upper_bound=self.min_distance)[0]).all()]
            if not trials:
                raise RuntimeError(f"BiasedPacker: no free placement for fragment {k} after {self.trials} trials")
            frames = [extend(frame, x, own) for x in trials]
            s = np.array([self.total(fr, len(frame.esters)) for fr in frames])
            w = np.exp(self.bias * (s - s.max()))
            frame = frames[rng.choice(len(frames), p=w / w.sum())]
        return new_cell(*merge(fragments, frame.positions, box), spec, self, seed)

    def propose(self, frame: Frame, local: np.ndarray, own: Frame, rng: np.random.Generator, edge: float) -> np.ndarray:
        """With fraction directed (only for bias > 0) through Motif.place, otherwise or on None a random placement."""
        if self.bias > 0 and self.motifs and len(frame.esters) and len(own.esters) and rng.random() < self.directed:
            motif = self.motifs[rng.choice(len(self.motifs), p=np.array(self.weights) / sum(self.weights))]
            if (x := motif.place(frame, int(rng.integers(len(frame.esters))), local, own, rng)) is not None:
                return x
        return Rotation.random(rng=rng).apply(local) + rng.random(3) * edge

    def total(self, frame: Frame, old: int) -> float:
        """Weighted sum of the scores of all pairs of new and already packed ester, both directions."""
        pairs = np.array(np.meshgrid(np.arange(old, len(frame.esters)), np.arange(old))).reshape(2, -1).T
        pairs = np.vstack([pairs, pairs[:, ::-1]])
        return sum(w * float(m.score(frame, pairs).sum()) for m, w in zip(self.motifs, self.weights))


def extend(frame: Frame, positions: np.ndarray, own: Frame) -> Frame:
    """Appends a fragment: atom and ester indices shifted, following esters only within the fragment."""
    following = np.where(own.following >= 0, own.following + len(frame.esters), -1)
    return Frame(np.vstack([frame.positions, positions]), frame.box, np.vstack([frame.esters, own.esters + len(frame.positions)]),
                 np.concatenate([frame.following, following]))


def merge(fragments: list[Cell], positions: np.ndarray, box: np.ndarray) -> tuple[Structure, Topology]:
    """Fragments to a cell: positions into the box, image_flags keep the molecules whole."""
    images = np.floor(positions @ np.linalg.inv(box))
    atoms = np.cumsum([0] + [len(f.structure.elements) for f in fragments])
    units = np.cumsum([0] + [int(f.topology.monomer_ids.max()) + 1 for f in fragments])
    structure = Structure(positions=positions - images @ box, elements=np.concatenate([f.structure.elements for f in fragments]),
                          box=box, origin=np.zeros(3), pbc=[True] * 3, image_flags=images)
    topology = Topology(bonds=np.concatenate([f.topology.bonds + a for f, a in zip(fragments, atoms)]),
                        bond_orders=np.concatenate([f.topology.bond_orders for f in fragments]),
                        monomer_ids=np.concatenate([f.topology.monomer_ids + u for f, u in zip(fragments, units)]),
                        head_tail=np.concatenate([f.topology.head_tail for f in fragments]))
    return structure, topology
