import numpy as np

from simsuite.cell import hashing


def test_field_hash_depends_on_content_not_layout() -> None:
    a = np.arange(6, dtype=np.float64).reshape(2, 3)
    h = hashing.field_hash("structure/positions", a)
    assert h == hashing.field_hash("structure/positions", a.astype(">f8"))
    assert h == hashing.field_hash("structure/positions", np.asfortranarray(a))
    assert h != hashing.field_hash("structure/positions", a.reshape(3, 2))
    assert h != hashing.field_hash("structure/velocities", a)
    assert h != hashing.field_hash("structure/positions", a.astype(np.float32))


def test_field_hash_strings() -> None:
    h = hashing.field_hash("structure/elements", np.array(["C", "H"]))
    assert h == hashing.field_hash("structure/elements", np.array(["C", "H"], dtype="U8"))
    assert h == hashing.field_hash("structure/elements", np.array(["C", "H"], dtype=object))
    assert h != hashing.field_hash("structure/elements", np.array(["CH"]))


def test_cell_id_and_input_hash() -> None:
    fh = {"structure/positions": "a", "structure/box": "b", "topology/bonds": "c"}
    assert hashing.cell_id(fh) == hashing.cell_id(dict(reversed(fh.items())))
    assert hashing.cell_id(fh) != hashing.cell_id({**fh, "topology/bonds": "d"})
    h = hashing.input_hash({"n": 1}, {"t": 2}, 42, {"lammps": "1"})
    assert h == hashing.input_hash({"n": 1}, {"t": 2}, 42, {"lammps": "1"})
    assert h != hashing.input_hash({"n": 1}, {"t": 2}, 43, {"lammps": "1"})
