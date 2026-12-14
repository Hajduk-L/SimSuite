from pathlib import Path

import h5py
import numpy as np
import pytest
from cellhelpers import new_cell

from simsuite.cell import CellStore, ForceFieldParams, ForceFieldTerm, HDF5CellStore, hashing


def test_roundtrip_is_lazy_and_identical(butane: dict, tmp_path: Path) -> None:
    cell = new_cell(butane)
    with cell.edit() as draft:
        draft.meta.status, draft.meta.reason, draft.meta.properties = "rejected", ["density"], {"rho": 0.8}
    store = CellStore.create({"type": "hdf5"})
    path = store.save(draft.cell, tmp_path / "cell.h5")
    loaded = store.load(path)
    assert loaded.meta == draft.cell.meta
    assert loaded.structure.velocities is None
    assert loaded.structure.elements.tolist() == ["C"] * 4 and np.array_equal(loaded.structure.positions, cell.structure.positions)
    assert hashing.fingerprint(loaded.materialize()) == cell.meta.field_hashes
    with h5py.File(path) as f:
        assert f["structure/positions"].attrs["unit"] == "Å" and f.attrs["cell_id"] == cell.meta.cell_id


def test_forcefield_and_corruption(butane: dict, tmp_path: Path) -> None:
    term = ForceFieldTerm(style="harmonic", atoms=[[0, 1]], type_ids=[0], coeffs=[[300.0, 1.5]])
    with new_cell(butane).edit() as draft:
        draft.forcefield = ForceFieldParams(name="gaff2", atom_types=["c3"] * 4, charges=np.zeros(4), terms={"bond": term}, special_bonds=np.zeros((2, 3)))
    store = HDF5CellStore()
    path = store.save(draft.cell, tmp_path / "ff.h5")
    loaded = store.load(path)
    assert loaded.forcefield.name == "gaff2" and loaded.forcefield.terms["bond"].style == "harmonic"
    assert hashing.cell_id(hashing.fingerprint(loaded)) == draft.cell.meta.cell_id
    with h5py.File(path, "r+") as f:
        f["structure/positions"][0, 0] = 99.0
    with pytest.raises(ValueError, match="Hash"):
        store.load(path).structure.positions
