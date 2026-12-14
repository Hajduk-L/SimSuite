from pathlib import Path

import numpy as np
import pytest
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from simsuite.build import BiasedPacker, Motif, ProximityRewirer, RDKitFragmentBuilder, groups
from simsuite.build.groups import Frame
from simsuite.build.spec import PolymerSpec
from simsuite.cell import Cell
from simsuite.engine import Engine, valence


class Snap(Engine, name="snap-test"):
    """Stand-in engine: on every pull places the head part so that the new bond is 1.54 Å long."""

    def run(self, cell: Cell, protocol, workdir: Path) -> Cell:
        pull = protocol.phases[0].restraints
        pos, n = cell.unwrapped.copy(), len(cell.structure.elements)
        bonds = [b for b in cell.topology.bonds.tolist() if tuple(b) not in pull]
        labels = connected_components(coo_matrix((np.ones(len(bonds)), tuple(np.array(bonds).T)), shape=(n, n)), directed=False)[1]
        for i, j in pull:
            u = (pos[j] - pos[i]) / np.linalg.norm(pos[j] - pos[i])
            pos[labels == labels[j]] += pos[i] + 1.54 * u - pos[j]
        with cell.edit() as d:
            d.structure.positions, d.structure.image_flags = pos, None
        return d.cell


class Stuck(Engine, name="stuck-test"):
    """Stand-in engine with which no bond forms."""

    def run(self, cell: Cell, protocol, workdir: Path) -> Cell:
        return cell


class Everything(Motif, name="everything-test"):
    def score(self, frame: Frame, pairs: np.ndarray) -> np.ndarray:
        return np.ones(len(pairs))

    def place(self, frame, target, local, own, rng):
        return None


def packed(p_r: float = 0.77) -> Cell:
    spec = PolymerSpec(name="PMMA", monomer="[*]CC([*])(C)C(=O)OC", units=6, chains=2, p_r=p_r, density=1.18)
    return BiasedPacker(bias=0.0).generate(spec, RDKitFragmentBuilder(length=2).build(spec, seed=1), seed=2)


def test_rewire_builds_target_chains(tmp_path: Path) -> None:
    cell = packed()
    out = ProximityRewirer(Snap(), cutoff=4.0, step=4.0, max_cutoff=24.0).apply(cell, tmp_path)
    mol, pos, unit = out.molecule_ids, groups.chain_position(out), out.topology.monomer_ids
    assert len(np.unique(mol)) == 2 and len(out.structure.elements) == len(cell.structure.elements) - 8
    for m in np.unique(mol):
        assert sorted(set(pos[mol == m].tolist())) == list(range(6)) and len(np.unique(unit[mol == m])) == 6
    assert valence.unpaired(out) == 0 and (out.topology.head_tail == 1).sum() == 12
    lengths = np.linalg.norm(np.diff(out.unwrapped[out.topology.bonds], axis=1)[:, 0], axis=1)
    assert lengths.max() < 2.0 and out.meta.parent_id is not None


def test_failed_bonds_are_locked_and_cell_kept(tmp_path: Path) -> None:
    cell = packed()
    out = ProximityRewirer(Stuck(), cutoff=30.0, max_cutoff=30.0, max_cycles=10).apply(cell, tmp_path)
    assert out.meta.cell_id == cell.meta.cell_id


def test_junction_dyads_follow_p_r() -> None:
    cell = packed(p_r=1.0)
    signs, unit = groups.stereo(cell, ends=True), cell.topology.monomer_ids
    pairs = ProximityRewirer(Stuck()).candidates(cell, 30.0, set(), np.random.default_rng(0))
    assert pairs and all(signs[unit[t]] != signs[unit[h]] for t, h in pairs)


def test_zipper_pairs_block_short_separation() -> None:
    cell = packed()
    rng = np.random.default_rng(0)
    assert not ProximityRewirer(Stuck(), motifs=[Everything()], weights=[1.0], min_separation=100).candidates(cell, 30.0, set(), rng)
    assert ProximityRewirer(Stuck(), motifs=[Everything()], weights=[1.0], min_separation=0).candidates(cell, 30.0, set(), rng)


def test_rewire_with_real_potential(tmp_path: Path) -> None:
    """On a GPU node: SIMSUITE_TEST_REWIRE=uma (with SIMSUITE_TEST_DEVICE) or dpa4 (with SIMSUITE_TEST_DPA4_MODEL)."""
    import os
    if not (kind := os.environ.get("SIMSUITE_TEST_REWIRE")):
        pytest.skip("SIMSUITE_TEST_REWIRE not set")
    from simsuite.engine import DPA4Potential, LammpsEngine, UMAPotential
    potential = UMAPotential(device=os.environ.get("SIMSUITE_TEST_DEVICE", "cpu")) if kind == "uma" else DPA4Potential(model=Path(os.environ["SIMSUITE_TEST_DPA4_MODEL"]))
    cell = packed()
    out = ProximityRewirer(LammpsEngine(potential), cutoff=4.0, step=1.0, max_cutoff=10.0, max_cycles=30).apply(cell, tmp_path)
    lengths = np.linalg.norm(np.diff(out.unwrapped[out.topology.bonds], axis=1)[:, 0], axis=1)
    cycles = sorted(p.name for p in tmp_path.iterdir())
    print(f"\n{kind}: molecules {len(np.unique(cell.molecule_ids))} -> {len(np.unique(out.molecule_ids))}, "
          f"cycles {len(cycles)}, longest bond {lengths.max():.2f} Å, unpaired {valence.unpaired(out)}, workdir {tmp_path}")
    assert len(np.unique(out.molecule_ids)) < len(np.unique(cell.molecule_ids))
    assert lengths.max() < 2.0 and valence.unpaired(out) == 0
