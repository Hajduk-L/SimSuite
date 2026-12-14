import numpy as np
import pytest
from cellhelpers import MemorySource, new_cell

from simsuite.cell import hashing, model
from simsuite.cell.cell import Cell, CellDraft


def test_new_cell_is_cast_readonly_and_hashed(butane: dict) -> None:
    cell = new_cell(butane)
    s = cell.structure
    assert s.positions.dtype == np.float64 and s.pbc.dtype == bool and cell.topology.bonds.dtype == np.int64
    assert not s.positions.flags.writeable and cell.meta.parent_id is None and cell.meta.format_version == 1
    assert cell.meta.cell_id == hashing.cell_id(cell.meta.field_hashes) == hashing.cell_id(hashing.fingerprint(cell))
    assert np.allclose(np.diff(cell.unwrapped[:, 0]), 1.0) and cell.molecule_ids.tolist() == [0, 0, 0, 0]
    assert cell.topology.angles.shape == (2, 3) and cell.materialize() is cell
    with pytest.raises(ValueError):
        s.positions[0, 0] = 1.0


def test_edit_content_links_parent_and_resets_evaluation(butane: dict) -> None:
    cell = new_cell(butane)
    with cell.edit() as draft:
        draft.meta.status, draft.meta.reason = "rejected", ["density"]
    rejected = draft.cell
    assert rejected.meta.cell_id == cell.meta.cell_id and rejected.meta.parent_id is None and rejected.meta.status == "rejected"
    with rejected.edit() as draft:
        draft.structure.positions = cell.structure.positions + 0.1
        draft.meta.run = "compute-1:/runs/abc/01_min"
    child = draft.cell
    assert child.meta.parent_id == cell.meta.cell_id and child.meta.cell_id != cell.meta.cell_id
    assert child.meta.status is None and child.meta.reason is None and child.meta.run == "compute-1:/runs/abc/01_min"
    assert child.meta.field_hashes["topology/bonds"] == cell.meta.field_hashes["topology/bonds"]
    assert child.topology is cell.topology or child.topology.bonds is cell.topology.bonds


def test_draft_keeps_lazy_fields_unloaded(butane: dict) -> None:
    cell = new_cell(butane)
    data = {k: np.asarray(v) for k, v, _ in model.walk(cell) if v is not None}
    src = MemorySource(data)
    groups = {n: model.build(k, n, {key: model.Lazy(src, key, cell.meta.field_hashes[key]) for key in data if key.startswith(n + "/")})
              for n, k in model.GROUPS.items() if any(key.startswith(n + "/") for key in data)}
    loaded = Cell(**groups, forcefield=None, meta=cell.meta, source=src)
    with loaded.edit() as draft:
        draft.structure.velocities = np.zeros((4, 3))
    assert src.loads == ["topology/bonds"]
    assert draft.cell.meta.parent_id == cell.meta.cell_id


def test_validation(butane: dict) -> None:
    cell = new_cell(butane)
    with pytest.raises(ValueError, match="velocities"):
        with cell.edit() as draft:
            draft.structure.velocities = np.zeros((3, 3))
    with pytest.raises(ValueError, match="bonds"):
        with cell.edit() as draft:
            draft.topology.bonds = [[0, 4], [1, 2], [2, 3]]
    with pytest.raises(ValueError, match="bond_orders"):
        with cell.edit() as draft:
            draft.topology.bond_orders = [1, 1]
    with pytest.raises(ValueError, match="input_hash"):
        with CellDraft() as draft:
            draft.structure = butane["structure"]
    with pytest.raises(AttributeError):
        cell.edit().structure.position = 1
