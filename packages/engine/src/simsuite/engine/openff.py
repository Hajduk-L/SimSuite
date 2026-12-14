"""OpenFFPotential: Sage without constraints, NAGL charges (adapted from an earlier UMA project), units real. LAMMPS binding in lammps_binding.py."""
from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar

import numpy as np
from rdkit import Chem

from ..cell import ReadableCell
from .base import Potential

BOND_TYPES = {1.0: Chem.BondType.SINGLE, 1.5: Chem.BondType.AROMATIC, 2.0: Chem.BondType.DOUBLE, 3.0: Chem.BondType.TRIPLE}


@dataclass
class OpenFFPotential(Potential, name="openff"):
    package: ClassVar[str] = "openff-toolkit"
    units: ClassVar[str] = "real"
    groups: ClassVar[tuple[str, ...]] = ("structure", "topology")
    force_field: str = "openff_unconstrained-2.2.1.offxml"
    charges: str = "openff-gnn-am1bcc-1.0.0.pt"


def to_rdkit(cell: ReadableCell) -> tuple[list[Chem.Mol], np.ndarray]:
    """Translator: one RDKit molecule per molecule of the cell with bond orders and formal charges, order = cell index per atom."""
    s, t = cell.structure, cell.topology
    ids = cell.molecule_ids
    order = np.concatenate([np.flatnonzero(ids == k) for k in np.unique(ids)])
    local = np.empty(len(ids), dtype=int)
    mols = []
    for k in np.unique(ids):
        atoms = np.flatnonzero(ids == k)
        local[atoms] = np.arange(len(atoms))
        mol = Chem.RWMol()
        for i in atoms.tolist():
            atom = Chem.Atom(str(s.elements[i]))
            atom.SetNoImplicit(True)
            atom.SetFormalCharge(int(t.formal_charges[i]) if t.formal_charges is not None else 0)
            mol.AddAtom(atom)
        for (i, j), o in zip(t.bonds.tolist(), t.bond_orders.tolist()):
            if ids[i] == k:
                mol.AddBond(int(local[i]), int(local[j]), BOND_TYPES[float(o)])
        Chem.SanitizeMol(mol)
        mols.append(mol.GetMol())
    return mols, order
