"""PostgresRepository against a real database, DSN from SIMSUITE_TEST_DSN, skipped otherwise."""
import os
import uuid

import numpy as np
import pytest
from cellhelpers import new_cell

from simsuite.cell import ForceFieldParams, ForceFieldTerm, hashing
from simsuite.repository import CellRepository
from simsuite.repository.blobs import decode
from simsuite.site import Site

DDL = {
    "cells": "CREATE TABLE {t} (cell_id text PRIMARY KEY, parent_id text, input_hash text NOT NULL, status text NOT NULL, run text, "
             "seed bigint NOT NULL, created timestamptz NOT NULL, format_version int NOT NULL, reason text[], field_hashes jsonb NOT NULL, "
             "texts jsonb, spec jsonb NOT NULL, recipe jsonb NOT NULL, provenance jsonb NOT NULL, properties jsonb)",
    "blobs": "CREATE TABLE {t} (hash text PRIMARY KEY, dtype text NOT NULL, unit text, shape int[] NOT NULL, nbytes bigint NOT NULL, "
             "file_id text NOT NULL, created timestamptz NOT NULL)",
}


class MemoryBlobs:
    """Blob store in memory, remembers the hashes of the uploads."""

    def __init__(self) -> None:
        self.data, self.uploads = {}, []

    def upload(self, data: bytes, key: str) -> str:
        self.uploads.append(key)
        self.data[f"file-{key}"] = data
        return f"file-{key}"

    def download(self, file_id: str) -> bytes:
        return self.data[file_id]


@pytest.fixture
def db() -> tuple[str, str, dict[str, str]]:
    """Empty schema with the tables cells and blobs."""
    psycopg = pytest.importorskip("psycopg")
    if not (dsn := os.environ.get("SIMSUITE_TEST_DSN")):
        pytest.skip("SIMSUITE_TEST_DSN not set")
    schema, tables = f"test_{uuid.uuid4().hex[:8]}", {n: f"db-{uuid.uuid4()}" for n in DDL}
    with psycopg.connect(dsn) as conn:
        conn.execute(f'CREATE SCHEMA "{schema}"')
        for n, ddl in DDL.items():
            conn.execute(ddl.format(t=f'"{schema}"."{tables[n]}"'))
    yield dsn, schema, tables
    with psycopg.connect(dsn) as conn:
        conn.execute(f'DROP SCHEMA "{schema}" CASCADE')


@pytest.fixture
def repo(db: tuple) -> CellRepository:
    """host and port from SIMSUITE_TEST_DSN as node, as if from site.yaml, blobs in memory."""
    from psycopg.conninfo import conninfo_to_dict, make_conninfo
    dsn, schema, tables = db
    info = conninfo_to_dict(dsn)
    node, port = {"address": info.pop("host", "localhost")}, int(info.pop("port", 5432))
    repo = CellRepository.create({"type": "postgres", "dsn": make_conninfo(**info), "schema": schema, "tables": tables,
                                  "blobs": None, "port": port, "node": node})
    repo.blobs = MemoryBlobs()
    return repo


def decide(cell, status: str, **meta):
    with cell.edit() as draft:
        draft.meta.status, draft.meta.reason = status, ["density"] if status == "rejected" else None
        for k, v in meta.items():
            setattr(draft.meta, k, v)
    return draft.cell


def test_add_get_roundtrip(repo: CellRepository, butane: dict) -> None:
    cell = decide(new_cell(butane), "accepted", properties={"rho": 1.2})
    assert repo.add(cell) == cell.meta.cell_id
    assert len(repo.blobs.uploads) == len([k for k in cell.meta.field_hashes])
    loaded = repo.get(cell.meta.cell_id[:8])
    assert loaded.meta == cell.meta
    assert np.array_equal(loaded.structure.positions, cell.structure.positions)
    assert hashing.fingerprint(loaded.materialize()) == cell.meta.field_hashes
    assert loaded.source.shape("structure/positions") == (4, 3)
    assert repo.add(cell) == cell.meta.cell_id and len(repo.query([])) == 1


def test_blob_dedup_and_history(repo: CellRepository, butane: dict) -> None:
    parent = decide(new_cell(butane), "accepted")
    repo.add(parent)
    n = len(repo.blobs.uploads)
    with parent.edit() as draft:
        draft.structure.positions = parent.structure.positions + 0.5
    child = decide(draft.cell, "accepted")
    repo.add(child)
    assert repo.blobs.uploads[n:] == [child.meta.field_hashes["structure/positions"]]
    assert [m.cell_id for m in repo.history(child.meta.cell_id)] == [child.meta.cell_id, parent.meta.cell_id]


def test_rejected_only_row(repo: CellRepository, butane: dict) -> None:
    cell = decide(new_cell(butane), "rejected")
    repo.add(cell)
    assert not repo.blobs.uploads
    assert repo.query([f"input_hash={cell.meta.input_hash}", "status=rejected"])[0] == cell.meta
    with pytest.raises(KeyError, match="rejected"):
        repo.get(cell.meta.cell_id)


def test_query(repo: CellRepository, butane: dict) -> None:
    light = decide(new_cell(butane | {"meta": butane["meta"] | {"seed": 1}}), "accepted", properties={"rho": 1.1})
    with light.edit() as draft:
        draft.structure.positions = light.structure.positions * 0.9
        draft.meta.seed = 2
    heavy = decide(draft.cell, "accepted", properties={"rho": 1.3})
    repo.add(light), repo.add(heavy)
    assert [m.seed for m in repo.query(["properties.rho>1.18"])] == [2]
    assert [m.seed for m in repo.query(["spec.n=4", "seed<=1"])] == [1]
    assert repo.query(["spec.missing=1"]) == []
    assert [m.seed for m in repo.query(["recipe.type=test", "status!=rejected"])] == [1, 2]


def test_texts_and_resolve(repo: CellRepository, butane: dict) -> None:
    term = ForceFieldTerm(style="harmonic", atoms=[[0, 1]], type_ids=[0], coeffs=[[300.0, 1.5]])
    with new_cell(butane).edit() as draft:
        draft.forcefield = ForceFieldParams(name="gaff2", atom_types=["c3"] * 4, charges=np.zeros(4), terms={"bond": term},
                                            special_bonds=np.zeros((2, 3)))
    cell = decide(draft.cell, "accepted")
    repo.add(cell)
    loaded = repo.get(cell.meta.cell_id)
    assert loaded.forcefield.name == "gaff2" and loaded.forcefield.terms["bond"].style == "harmonic"
    assert loaded.forcefield.atom_types.tolist() == ["c3"] * 4
    assert [m.cell_id for m in repo.query(["texts.forcefield/name=gaff2"])] == [cell.meta.cell_id]
    assert decode(repo.blobs.data[f"file-{cell.meta.field_hashes['structure/positions']}"]).shape == (4, 3)
    with pytest.raises(KeyError, match="no cell"):
        repo.resolve("00000000")


def test_site_postgres_directory(db: tuple, butane: dict, tmp_path) -> None:
    """End to end through site.yaml: rows in PostgreSQL, blobs as files in the directory, both on the registered node."""
    from psycopg.conninfo import conninfo_to_dict, make_conninfo
    dsn, schema, tables = db
    info = conninfo_to_dict(dsn)
    host, port = info.pop("host", "localhost"), int(info.pop("port", 5432))
    (tmp_path / "site.yaml").write_text(f"""
node: {{name: compute-1}}
hub: {{name: data-1, address: {host}}}
services:
  repository: {{type: postgres, node: data-1, port: {port}, dsn: "{make_conninfo(**info)}", schema: {schema}, tables: {tables},
                blobs: {{type: directory, node: data-1, path: "{tmp_path / 'blobs'}"}}}}
""")
    repo = Site.load(tmp_path / "site.yaml").service("repository", CellRepository)
    cell = decide(new_cell(butane), "accepted")
    repo.add(cell)
    assert hashing.fingerprint(repo.get(cell.meta.cell_id).materialize()) == cell.meta.field_hashes
    assert len(list((tmp_path / "blobs").rglob("*.h5"))) == len(cell.meta.field_hashes)
