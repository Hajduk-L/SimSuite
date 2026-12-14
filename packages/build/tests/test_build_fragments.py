import numpy as np
import pytest

from simsuite.build import groups
from simsuite.build.fragments import RDKitFragmentBuilder
from simsuite.build.spec import PolymerSpec

PMMA = dict(name="PMMA", monomer="[*]CC([*])(C)C(=O)OC", units=10, chains=2, density=1.18)


def dyads(signs: np.ndarray) -> np.ndarray:
    s = signs[1:]
    return s[1:] * s[:-1]


def test_fragments_count_atoms_and_meta() -> None:
    frags = RDKitFragmentBuilder(length=5).build(PolymerSpec(**PMMA, p_r=0.77), seed=1)
    f = frags[0]
    assert len(frags) == 4 and len(f.structure.elements) == 5 * 15 + 2
    assert f.topology.head_tail.tolist().count(1) == 5 and f.topology.head_tail.tolist().count(2) == 5
    assert sorted(set(f.topology.monomer_ids.tolist())) == list(range(5))
    assert f.meta.spec["p_r"] == 0.77 and f.meta.provenance["rdkit"] and f.meta.seed != frags[1].meta.seed
    with pytest.raises(ValueError):
        RDKitFragmentBuilder(length=3).build(PolymerSpec(**PMMA, p_r=0.77), seed=1)


@pytest.mark.parametrize("p_r, dyad", [(1.0, -1), (0.0, 1)])
def test_tacticity_is_geometric(p_r: float, dyad: int) -> None:
    for f in RDKitFragmentBuilder(length=6).build(PolymerSpec(**PMMA | {"units": 6, "chains": 1}, p_r=p_r), seed=3):
        signs, full = groups.stereo(f), groups.stereo(f, ends=True)
        assert signs[0] == 0 and np.all(dyads(signs) == dyad)
        assert np.all(full[1:] * full[:-1] == dyad)


def test_esters_and_frame() -> None:
    f = RDKitFragmentBuilder(length=5).build(PolymerSpec(**PMMA, p_r=0.77), seed=2)[0]
    fr = groups.frame(f)
    el = f.structure.elements
    assert fr.esters.shape == (5, 4) and (el[fr.esters[:, 1]] == "O").all() and (el[fr.esters[:, 3]] == "C").all()
    assert fr.following.tolist() == [1, 2, 3, 4, -1]


def test_atactic_statistics() -> None:
    frags = RDKitFragmentBuilder(length=5).build(PolymerSpec(**PMMA | {"units": 5, "chains": 24}, p_r=0.77), seed=5)
    racemo = np.mean(np.concatenate([dyads(groups.stereo(f)) == -1 for f in frags]))
    assert 0.62 < racemo < 0.92


def test_ends_and_chain_position() -> None:
    f = RDKitFragmentBuilder(length=4).build(PolymerSpec(**PMMA | {"units": 4, "chains": 1}, p_r=0.77), seed=4)[0]
    heads, tails = groups.ends(f)
    t = f.topology
    assert len(heads) == 1 and len(tails) == 1 and t.monomer_ids[heads[0]] == 0 and t.monomer_ids[tails[0]] == 3
    assert (groups.chain_position(f) == t.monomer_ids).all()
    el = f.structure.elements
    assert sum(el[j] == "H" for i, j in t.bonds.tolist() if i == heads[0]) + sum(el[i] == "H" for i, j in t.bonds.tolist() if j == heads[0]) == 3
