from types import SimpleNamespace as NS

import numpy as np

from simsuite.cell import derived

BUTANE = np.array([[0, 1], [1, 2], [2, 3]])


def test_masses() -> None:
    assert np.allclose(derived.masses(NS(elements=np.array(["C", "H", "O"]))), [12.011, 1.008, 15.999])


def test_angles_and_dihedrals() -> None:
    t = NS(bonds=BUTANE)
    assert derived.angles(t).tolist() == [[0, 1, 2], [1, 2, 3]]
    assert derived.dihedrals(t).tolist() == [[0, 1, 2, 3]]
    assert derived.angles(NS(bonds=np.zeros((0, 2), dtype=np.int64))).shape == (0, 3)


def test_molecule_ids() -> None:
    c = NS(structure=NS(positions=np.zeros((6, 3))), topology=NS(bonds=BUTANE))
    assert derived.molecule_ids(c).tolist() == [0, 0, 0, 0, 1, 2]
    assert derived.molecule_ids(NS(structure=c.structure, topology=None)).tolist() == list(range(6))


def test_unwrap_with_bonds_and_flags() -> None:
    box = np.diag([10.0, 10.0, 10.0])
    chain = np.array([[9.0, 5, 5], [0.0, 5, 5], [1.0, 5, 5], [2.0, 5, 5], [5.0, 5, 5]])
    s = NS(positions=chain, box=box, pbc=np.array([True, True, True]), image_flags=None)
    out = derived.unwrap(NS(structure=s, topology=NS(bonds=BUTANE)))
    assert np.allclose(np.diff(out[:4, 0]), 1.0) and np.allclose(out[4], chain[4])
    flags = np.array([[0, 0, 0], [1, 0, 0], [1, 0, 0], [1, 0, 0], [0, 0, 0]])
    assert np.allclose(derived.unwrap(NS(structure=NS(positions=chain, box=box, image_flags=flags), topology=None))[:4, 0], [9, 10, 11, 12])
