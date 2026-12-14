"""RDKitFragmentBuilder: oligomers with stereochemistry from p_r, translator from RDKit mol to cell groups."""
from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
from rdkit import Chem
from rdkit.Chem import AllChem

from ..cell import Cell, Structure, Topology
from . import groups
from .base import FragmentBuilder, new_cell
from .spec import PolymerSpec


@dataclass
class RDKitFragmentBuilder(FragmentBuilder, name="rdkit"):
    package = "rdkit"
    length: int = 5

    def build(self, spec: PolymerSpec, seed: int) -> list[Cell]:
        if (spec.chains * spec.units) % self.length:
            raise ValueError(f"chains * units = {spec.chains * spec.units} is not divisible by length = {self.length}")
        rng = np.random.default_rng(seed)
        return [self.fragment(spec, int(rng.integers(2**31))) for _ in range(spec.chains * spec.units // self.length)]

    def fragment(self, spec: PolymerSpec, seed: int) -> Cell:
        """Oligomer with Bernoulli dyads: set tags, embed, check signs geometrically, flip deviations."""
        rng, mol = np.random.default_rng(seed), oligomer(spec.monomer, self.length)
        centers = sorted((mol.GetAtomWithIdx(i).GetIntProp("unit"), i) for i, _ in
                         Chem.FindMolChiralCenters(mol, includeUnassigned=True, useLegacyImplementation=False)
                         if mol.GetAtomWithIdx(i).HasProp("role") and mol.GetAtomWithIdx(i).GetIntProp("role") == 2)
        want = np.cumprod([rng.choice([-1, 1])] + [-1 if rng.random() < spec.p_r else 1 for _ in range(self.length - 1)])
        for _, i in centers:
            mol.GetAtomWithIdx(i).SetChiralTag(Chem.CHI_TETRAHEDRAL_CW)
        for attempt in range(2):
            structure, topology = to_groups(embed(mol, seed))
            signs = groups.stereo(Cell(structure, topology, None, None), ends=True)
            if all(signs[u] == want[u] for u, _ in centers):
                if signs[0] != want[0]:
                    topology = swap_head(structure, topology)
                return new_cell(structure, topology, spec, self, seed)
            for u, i in centers:
                if signs[u] != want[u]:
                    mol.GetAtomWithIdx(i).InvertChirality()
        raise RuntimeError(f"stereochemistry cannot be set for seed {seed}")


def swap_head(structure: Structure, topology: Topology) -> Topology:
    """Head of the first unit is CH3 like the α-methyl: swapping roles flips the sign, the chemistry stays the same."""
    nb, role, el = groups.neighbors(Cell(structure, topology, None, None)), topology.head_tail.copy(), structure.elements
    head, tail = (int(np.flatnonzero((role == r) & (topology.monomer_ids == 0))[0]) for r in (1, 2))
    methyl = next(k for k, _ in nb[tail] if k != head and role[k] == 0 and sum(el[m] == "H" for m, _ in nb[k]) == 3)
    role[head], role[methyl] = 0, 1
    return replace(topology, head_tail=role)


def oligomer(monomer: str, length: int) -> Chem.Mol:
    """length units head to tail, ends with H, atoms carry unit and role (1 head, 2 tail)."""
    mon = Chem.MolFromSmiles(monomer)
    dummies = [a.GetIdx() for a in mon.GetAtoms() if a.GetAtomicNum() == 0]
    head, tail = (mon.GetAtomWithIdx(d).GetNeighbors()[0].GetIdx() for d in dummies)
    combo = Chem.MolFromSmiles("[H][*:1]", sanitize=False)
    for k in range(length):
        unit = Chem.RWMol(mon)
        for a in unit.GetAtoms():
            a.SetIntProp("unit", k)
            a.SetIntProp("role", {head: 1, tail: 2}.get(a.GetIdx(), 0))
        unit.GetAtomWithIdx(dummies[0]).SetAtomMapNum(k + 1)
        unit.GetAtomWithIdx(dummies[1]).SetAtomMapNum(k + 2)
        combo = Chem.CombineMols(combo, unit)
    combo = Chem.CombineMols(combo, Chem.MolFromSmiles(f"[H][*:{length + 1}]", sanitize=False))
    return Chem.RemoveHs(Chem.molzip(combo))


def embed(mol: Chem.Mol, seed: int) -> Chem.Mol:
    Chem.AssignStereochemistry(mol, force=True, cleanIt=True)
    full = Chem.AddHs(mol)
    params = AllChem.ETKDGv3()
    params.randomSeed = seed
    if AllChem.EmbedMolecule(full, params) != 0:
        raise RuntimeError(f"embedding with seed {seed} failed")
    return full


def to_groups(mol: Chem.Mol) -> tuple[Structure, Topology]:
    """Translator: RDKit mol with conformer to Structure and Topology, H inherit unit from their neighbor, box with 5 Å margin."""
    pos = mol.GetConformer().GetPositions()
    owner = [a if a.HasProp("unit") else a.GetNeighbors()[0] for a in mol.GetAtoms()]
    bonds = [(b.GetBeginAtomIdx(), b.GetEndAtomIdx()) for b in mol.GetBonds()]
    lo, hi = pos.min(0) - 5.0, pos.max(0) + 5.0
    structure = Structure(positions=pos, elements=np.array([a.GetSymbol() for a in mol.GetAtoms()]), box=np.diag(hi - lo), origin=lo,
                          pbc=np.zeros(3, dtype=bool))
    topology = Topology(bonds=np.array(bonds, dtype=np.int64), bond_orders=np.array([b.GetBondTypeAsDouble() for b in mol.GetBonds()]),
                        monomer_ids=np.array([o.GetIntProp("unit") for o in owner], dtype=np.int64),
                        head_tail=np.array([a.GetIntProp("role") if a.HasProp("role") else 0 for a in mol.GetAtoms()], dtype=np.int8))
    return structure, topology
