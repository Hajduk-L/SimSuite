from dataclasses import dataclass

import numpy as np
import pytest
from scipy.spatial import cKDTree

from simsuite.build import BiasedPacker, DipolePair, Motif, RDKitFragmentBuilder, groups
from simsuite.build.groups import Frame, minimum_image
from simsuite.build.spec import PolymerSpec

SPEC = PolymerSpec(name="PMMA", monomer="[*]CC([*])(C)C(=O)OC", units=10, chains=2, p_r=0.77, density=1.18)


@pytest.fixture(scope="module")
def fragments() -> list:
    return RDKitFragmentBuilder(length=5).build(SPEC, seed=1)


def test_packed_cell_is_valid(fragments: list) -> None:
    cell = BiasedPacker(motifs=[DipolePair()], weights=[1.0]).generate(SPEC, fragments, seed=2)
    s, edge = cell.structure, cell.structure.box[0, 0]
    assert len(s.elements) == sum(len(f.structure.elements) for f in fragments) and s.pbc.all()
    assert (s.positions >= 0).all() and (s.positions < edge).all()
    lengths = np.linalg.norm(np.diff(cell.unwrapped[cell.topology.bonds], axis=1)[:, 0], axis=1)
    assert lengths.max() < 1.6
    owner = np.repeat(np.arange(len(fragments)), [len(f.structure.elements) for f in fragments])
    close = cKDTree(s.positions, boxsize=edge).query_pairs(2.0, output_type="ndarray")
    assert (owner[close[:, 0]] == owner[close[:, 1]]).all()
    assert cell.meta.recipe == {"type": "biased"} and cell.meta.spec["name"] == "PMMA"
    assert len(set(cell.topology.monomer_ids.tolist())) == 20


@dataclass
class Near(Motif, name="near-test"):
    """Test motif: score falls with the distance of the carbonyl C, so the bias acts on every trial."""

    def score(self, frame: Frame, pairs: np.ndarray) -> np.ndarray:
        d = frame.positions[frame.esters[pairs[:, 0], 0]] - frame.positions[frame.esters[pairs[:, 1], 0]]
        return np.exp(-np.linalg.norm(minimum_image(d, frame.box), axis=1) / 3.0)

    def place(self, frame: Frame, target: int, local: np.ndarray, own: Frame, rng: np.random.Generator) -> None:
        return None


def test_bias_selects_high_scores(fragments: list) -> None:
    def nearest(bias: float) -> float:
        cell = BiasedPacker(motifs=[Near()], weights=[1.0], bias=bias).generate(SPEC, fragments, seed=3)
        c = cell.structure.positions[groups.esters(cell)[:, 0]]
        d = np.linalg.norm(minimum_image(c[:, None] - c[None], cell.structure.box), axis=2)
        other = cell.topology.monomer_ids[groups.esters(cell)[:, 0]] // 5
        return float(np.where(other[:, None] != other[None], d, np.inf).min(1).mean())
    assert nearest(20.0) < nearest(0.0) - 1.0


def test_errors(fragments: list) -> None:
    with pytest.raises(RuntimeError):
        BiasedPacker(min_distance=8.0, trials=20).generate(SPEC, fragments, seed=1)
    with pytest.raises(ValueError):
        BiasedPacker(motifs=[DipolePair()], weights=[]).generate(SPEC, fragments, seed=1)


def test_directed_trials_build_dipole_pairs() -> None:
    spec = PolymerSpec(name="PMMA", monomer="[*]CC([*])(C)C(=O)OC", units=10, chains=2, p_r=0.77, density=1.18)
    monomers = RDKitFragmentBuilder(length=1).build(spec, seed=1)

    def pairs(bias: float) -> float:
        cell = BiasedPacker(motifs=[DipolePair()], weights=[1.0], bias=bias).generate(spec, monomers, seed=0)
        e = np.arange(len(groups.esters(cell)))
        return float(DipolePair().score(groups.frame(cell), np.array(np.meshgrid(e, e)).reshape(2, -1).T[e.repeat(len(e)) != np.tile(e, len(e))]).sum())
    assert pairs(3.0) > pairs(0.0) + 2.0
