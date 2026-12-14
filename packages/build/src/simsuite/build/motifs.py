"""Zipper motifs: score per ester pair in [0, 1], geometry values estimated, calibration through control cells."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.spatial.transform import Rotation

from .base import Motif
from .groups import Frame, minimum_image, outward, unit


def perpendicular(u: np.ndarray, rng: np.random.Generator, toward: np.ndarray | None = None, spread: float = 60.0) -> np.ndarray:
    """Unit vector perpendicular to u, uniformly distributed without toward, otherwise scattered around toward up to spread degrees."""
    if toward is None:
        return unit(np.cross(u, rng.normal(size=3)))
    base = unit(toward - (toward @ u) * u)
    return Rotation.from_rotvec(unit(u) * np.radians(rng.uniform(-spread, spread))).apply(base)


def attach(local: np.ndarray, own: Frame, b: int, exact: np.ndarray, own_exact: np.ndarray, loose: np.ndarray, own_loose: np.ndarray) -> np.ndarray:
    """Rotates the fragment so that own_exact points exactly at exact and own_loose as close as possible at loose, carbonyl C of b at the origin."""
    rot = Rotation.align_vectors([exact, loose], [own_exact, own_loose], weights=[np.inf, 1])[0]
    return rot.apply(local - local[own.esters[b, 0]])


def ramp(r: np.ndarray, r_max: float) -> np.ndarray:
    """1 up to r_max / 2, then linearly to 0 at r_max."""
    return np.clip(2 * (r_max - r) / r_max, 0, 1)


@dataclass
class DipolePair(Motif, name="dipole"):
    """(a) Antiparallel C=O pairs: both distances O_i to C_j small, angle of the C=O vectors large."""

    r_max: float = 5.0
    angle_min: float = 140.0
    separation: float = 4.0
    spread: float = 30.0

    def score(self, frame: Frame, pairs: np.ndarray) -> np.ndarray:
        p, e, box = frame.positions, frame.esters, frame.box
        (c_i, o_i), (c_j, o_j) = ((p[e[pairs[:, k], 0]], p[e[pairs[:, k], 1]]) for k in (0, 1))
        r = np.maximum(np.linalg.norm(minimum_image(o_i - c_j, box), axis=1), np.linalg.norm(minimum_image(o_j - c_i, box), axis=1))
        u_i, u_j = minimum_image(o_i - c_i, box), minimum_image(o_j - c_j, box)
        cos = (u_i * u_j).sum(1) / (np.linalg.norm(u_i, axis=1) * np.linalg.norm(u_j, axis=1))
        return ramp(r, self.r_max) * (np.degrees(np.arccos(np.clip(cos, -1, 1))) >= self.angle_min)

    def place(self, frame: Frame, target: int, local: np.ndarray, own: Frame, rng: np.random.Generator) -> np.ndarray:
        """C=O of a new ester antiparallel above the target, stacked at distance separation along the normal of the ester plane."""
        p, e, b = frame.positions, frame.esters, int(rng.integers(len(own.esters)))
        bond = minimum_image(p[e[target, 1]] - p[e[target, 0]], frame.box)
        u, out = unit(bond), outward(p, e[[target]], frame.box)[0]
        n = perpendicular(u, rng, rng.choice([-1, 1]) * np.cross(u, out), self.spread)
        side = rng.choice([-1, 1]) * unit(out - (out @ u) * u)
        own_bond = local[own.esters[b, 1]] - local[own.esters[b, 0]]
        x = attach(local, own, b, -u, unit(own_bond), side, outward(local, own.esters[[b]], own.box)[0])
        return x + p[e[target, 0]] + bond + self.separation * n


@dataclass
class Interdigitation(Motif, name="interdigit"):
    """(b) Ester j lies between ester i and its following ester along the chain."""

    r_max: float = 7.0
    offset: float = 5.5

    def score(self, frame: Frame, pairs: np.ndarray) -> np.ndarray:
        p, e, box = frame.positions, frame.esters, frame.box
        i, j = pairs[:, 0], pairs[:, 1]
        f = frame.following[i]
        c_i, c_f = p[e[i, 0]], p[e[np.maximum(f, 0), 0]]
        middle = c_i + minimum_image(c_f - c_i, box) / 2
        d = np.linalg.norm(minimum_image(p[e[j, 0]] - middle, box), axis=1)
        return ramp(d, self.r_max) * (f >= 0) * (j != f)

    def place(self, frame: Frame, target: int, local: np.ndarray, own: Frame, rng: np.random.Generator) -> np.ndarray | None:
        """Carbonyl C of a new ester into the gap between target and following ester, its outward direction into the target chain."""
        f = frame.following[target]
        if f < 0:
            return None
        p, e, b = frame.positions, frame.esters, int(rng.integers(len(own.esters)))
        c_i = p[e[target, 0]]
        c_f = c_i + minimum_image(p[e[f, 0]] - c_i, frame.box)
        out = unit(outward(p, e[[target, f]], frame.box).sum(0))
        x = attach(local, own, b, -out, outward(local, own.esters[[b]], own.box)[0], perpendicular(out, rng), local[own.esters[b, 1]] - local[own.esters[b, 0]])
        return x + (c_i + c_f) / 2 + self.offset * out
