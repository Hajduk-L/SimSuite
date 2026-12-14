"""Translator Cell to LAMMPS: write the data file for atom_style atomic, read the state of the running instance in metal."""
from __future__ import annotations

import ctypes
from pathlib import Path
from typing import Any

import numpy as np
from ase.data import atomic_masses, atomic_numbers

from ..cell import ReadableCell

IMGBITS, IMGMAX = 10, 512


def write_atomic(cell: ReadableCell, path: Path) -> None:
    """units metal, type per element in alphabetical order with mass, image_flags and velocities written as well."""
    s = cell.structure
    types = sorted(set(s.elements.tolist()))
    (lx, _, _), (xy, ly, _), (xz, yz, lz) = s.box
    lo = s.origin
    flags = s.image_flags if s.image_flags is not None else np.zeros((len(s.elements), 3), dtype=int)
    lines = ["LAMMPS data file (SimSuite)", "", f"{len(s.elements)} atoms", f"{len(types)} atom types", "",
             f"{lo[0]} {lo[0] + lx} xlo xhi", f"{lo[1]} {lo[1] + ly} ylo yhi", f"{lo[2]} {lo[2] + lz} zlo zhi"]
    lines += [f"{xy} {xz} {yz} xy xz yz"] if any((xy, xz, yz)) else []
    lines += ["", "Masses", ""] + [f"{k + 1} {atomic_masses[atomic_numbers[e]]} # {e}" for k, e in enumerate(types)]
    lines += ["", "Atoms # atomic", ""] + [f"{i + 1} {types.index(e) + 1} {x} {y} {z} {a} {b} {c}"
                                          for i, (e, (x, y, z), (a, b, c)) in enumerate(zip(s.elements, s.positions, flags))]
    if s.velocities is not None:
        lines += ["", "Velocities", ""] + [f"{i + 1} {vx} {vy} {vz}" for i, (vx, vy, vz) in enumerate(s.velocities)]
    Path(path).write_text("\n".join(lines) + "\n")


def inject_velocities(lmp: Any, velocities: np.ndarray, order: np.ndarray, units: str) -> None:
    """Velocities of the cell (Å/ps) per LAMMPS ID in the units of the potential."""
    v = velocities[order].ravel() / (1000.0 if units == "real" else 1.0)
    lmp.scatter_atoms("v", 1, 3, (ctypes.c_double * len(v))(*v))


def extract(lmp: Any, order: np.ndarray, units: str) -> dict[str, np.ndarray]:
    """Positions, velocities (Å/ps), box, origin and image_flags in cell order, order = cell index per LAMMPS ID."""
    n = len(order)
    by_id = {k: np.array(lmp.gather_atoms(k, 1, 3)[:]).reshape(n, 3) for k in ("x", "v")}
    image = np.array(lmp.gather_atoms("image", 0, 1)[:])
    flags = np.stack([((image >> (IMGBITS * k)) & (2 * IMGMAX - 1)) - IMGMAX for k in range(3)], axis=1)
    lo, hi, xy, yz, xz, _, _ = lmp.extract_box()
    out = {"positions": np.empty((n, 3)), "velocities": np.empty((n, 3)), "image_flags": np.empty((n, 3), dtype=np.int32)}
    out["positions"][order], out["image_flags"][order] = by_id["x"], flags
    out["velocities"][order] = by_id["v"] * (1000.0 if units == "real" else 1.0)
    out["box"] = np.array([[hi[0] - lo[0], 0, 0], [xy, hi[1] - lo[1], 0], [xz, yz, hi[2] - lo[2]]])
    out["origin"] = np.array(lo)
    return out
