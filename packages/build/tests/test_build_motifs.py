import numpy as np
import pytest

from simsuite.build import RDKitFragmentBuilder, groups
from simsuite.build.groups import Frame, unit
from simsuite.build.packer import extend
from simsuite.build.spec import PolymerSpec
from simsuite.build.motifs import DipolePair, Interdigitation, ramp

BOX = np.eye(3) * 20.0
ESTERS = np.array([[0, 1, 0, 0], [2, 3, 0, 0]])


def dipole_frame(o1: list[float], shift: float = 0.0) -> Frame:
    pos = np.array([[0, 0, 0], [1.2, 0, 0], [1.2 + shift, 3.0, 0], o1], dtype=float)
    pos[3, 0] += shift
    return Frame(pos, BOX, ESTERS, np.array([-1, -1]))


def test_dipole_pair() -> None:
    pairs = np.array([[0, 1]])
    assert np.allclose(DipolePair(r_max=4.0).score(dipole_frame([0.0, 3.0, 0]), pairs), 0.5)
    assert np.allclose(DipolePair().score(dipole_frame([2.4, 3.0, 0]), pairs), 0.0)
    assert np.allclose(DipolePair(r_max=4.0).score(dipole_frame([0.0, 3.0, 0], shift=20.0), pairs), 0.5)
    assert DipolePair().score(dipole_frame([0.0, 3.0, 0]), np.zeros((0, 2), dtype=int)).shape == (0,)


def test_interdigitation() -> None:
    pos = np.array([[0, 0, 0], [4, 0, 0], [2, 1, 0], [2, 9, 0]], dtype=float)
    frame = Frame(pos, BOX, np.array([[0, 0, 0, 0], [1, 1, 0, 0], [2, 2, 0, 0], [3, 3, 0, 0]]), np.array([1, -1, -1, -1]))
    assert np.allclose(Interdigitation(r_max=5.0).score(frame, np.array([[0, 2], [0, 3], [1, 2], [0, 1]])), [1.0, 0.0, 0.0, 0.0])


@pytest.fixture(scope="module")
def pair() -> tuple:
    spec = PolymerSpec(name="PMMA", monomer="[*]CC([*])(C)C(=O)OC", units=5, chains=2, p_r=0.77, density=1.18)
    target = RDKitFragmentBuilder(length=5).build(spec, seed=1)[0]
    mono = RDKitFragmentBuilder(length=1).build(spec, seed=2)[0]
    empty = Frame(np.zeros((0, 3)), BOX * 2, np.zeros((0, 4), dtype=int), np.zeros(0, dtype=int))
    return extend(empty, target.unwrapped - target.unwrapped.mean(0) + 20, groups.frame(target)), mono.unwrapped - mono.unwrapped.mean(0), groups.frame(mono)


def test_dipole_place_stacks_antiparallel(pair: tuple) -> None:
    frame, local, own = pair
    rng = np.random.default_rng(0)
    for target in range(5):
        new = extend(frame, DipolePair().place(frame, target, local, own, rng), own)
        c, o = new.positions[new.esters[:, 0]], new.positions[new.esters[:, 1]]
        cos = unit(o[target] - c[target]) @ unit(o[5] - c[5])
        assert cos < -0.999 and DipolePair().score(new, np.array([[target, 5]]))[0] > 0.3


def test_interdigit_place(pair: tuple) -> None:
    frame, local, own = pair
    rng = np.random.default_rng(0)
    assert Interdigitation().place(frame, 4, local, own, rng) is None
    new = extend(frame, Interdigitation().place(frame, 1, local, own, rng), own)
    assert np.isclose(Interdigitation().score(new, np.array([[1, 5]]))[0], ramp(np.array(5.5), 7.0))
