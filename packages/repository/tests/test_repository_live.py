"""Cell database against a real server, configuration as JSON in SIMSUITE_TEST_REPOSITORY, skipped otherwise.

Run only against test tables and a test folder: the database is meant for adding only.
Example:  {"type": "postgres", "dsn": "dbname=cells", "schema": "test", "tables": {"cells": "cells", "blobs": "blobs"},
           "blobs": {"type": "directory", "path": "/srv/simsuite/test-blobs"}}
"""
import json
import os

import numpy as np
import pytest
from cellhelpers import new_cell
from test_repository_backends import decide

from simsuite.cell import hashing
from simsuite.repository import CellRepository


@pytest.fixture
def repo() -> CellRepository:
    if not (cfg := os.environ.get("SIMSUITE_TEST_REPOSITORY")):
        pytest.skip("SIMSUITE_TEST_REPOSITORY not set")
    return CellRepository.create(json.loads(cfg))


def test_live_roundtrip(repo: CellRepository, butane: dict) -> None:
    """New cell per run through random positions, parent cell, child cell with shared blobs, rejected cell."""
    with new_cell(butane).edit() as draft:
        draft.structure.positions = draft.structure.positions + np.random.default_rng().random((4, 3))
    parent = decide(draft.cell, "accepted", properties={"rho": 1.2})
    assert repo.add(parent) == parent.meta.cell_id
    loaded = repo.get(parent.meta.cell_id[:12])
    assert loaded.meta == parent.meta and loaded.source.shape("structure/positions") == (4, 3)
    assert hashing.fingerprint(loaded.materialize()) == parent.meta.field_hashes

    with parent.edit() as draft:
        draft.structure.positions = parent.structure.positions + 0.5
    child = decide(draft.cell, "accepted")
    repo.add(child)
    assert [m.cell_id for m in repo.history(child.meta.cell_id)] == [child.meta.cell_id, parent.meta.cell_id]
    assert repo.get(child.meta.cell_id).topology.bonds.tolist() == parent.topology.bonds.tolist()

    with parent.edit() as draft:
        draft.structure.positions = parent.structure.positions * 0.9
    rejected = decide(draft.cell, "rejected")
    repo.add(rejected)
    hits = repo.query([f"input_hash={rejected.meta.input_hash}", "status=rejected"])
    assert rejected.meta.cell_id in [m.cell_id for m in hits]
    with pytest.raises(KeyError, match="rejected"):
        repo.get(rejected.meta.cell_id)

    assert repo.add(parent) == parent.meta.cell_id
    repo._insert({"cells": [vars(parent.meta) | {"texts": None}]})
    assert [m.cell_id for m in repo.query([f"cell_id={parent.meta.cell_id}"])] == [parent.meta.cell_id]
