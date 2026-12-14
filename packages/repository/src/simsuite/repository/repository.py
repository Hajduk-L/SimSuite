"""Cell database: stores decided cells, all logic lives here, specializations provide only the transport."""
from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import asdict, fields
from datetime import UTC, datetime
from typing import Any

import numpy as np

from ..cell.cell import Cell, ReadableCell, assemble
from ..cell.model import Lazy, Meta, walk
from ..registry import Registered
from .blobs import BlobFieldSource, BlobStore, encode

META = [f.name for f in fields(Meta)]
COLUMNS = [*META, "texts"]
# the database returns created as an ISO string in UTC like CellDraft, the same for SQL and REST
ISO_UTC = """to_char("created" AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"+00:00"') AS created"""
SELECT = ", ".join(ISO_UTC if c == "created" else f'"{c}"' for c in COLUMNS)
KEYS = {"cells": "cell_id", "blobs": "hash"}                        # primary key per table
CONDITION = re.compile(r"^([\w./]+)\s*(!=|<=|>=|=|<|>)\s*(.*)$")


def marks(n: int) -> str:
    """n placeholders for an IN list."""
    return ", ".join(["%s"] * n)


def number(value: str) -> int | float | str:
    """Value as int, then float, otherwise str."""
    for kind in (int, float):
        try:
            return kind(value)
        except ValueError:
            pass
    return value


def where_sql(where: list[str]) -> tuple[str, list]:
    """Conditions "key op value" as AND-joined SQL with %s parameters, keys checked against COLUMNS."""
    parts, params = [], []
    for condition in where:
        if not (m := CONDITION.match(condition)):
            raise ValueError(f"condition {condition!r} is not 'key op value'")
        column, *path = m[1].split(".")
        if column not in COLUMNS:
            raise KeyError(f"unknown field {column!r}, fields: {COLUMNS}")
        op = "<>" if m[2] == "!=" else m[2]
        if not path:
            parts.append(f'"{column}" {op} %s')
            params.append(m[3])
            continue
        value = number(m[3])
        cast = "::numeric" if isinstance(value, (int, float)) else ""
        parts.append(f'("{column}" #>> %s){cast} {op} %s')
        params += [path, value]
    return " AND ".join(parts) or "TRUE", params


def meta_of(row: dict[str, Any]) -> dict[str, Any]:
    return {k: row[k] for k in META}


class CellRepository(Registered, ABC):
    """Root of the cell database. Specializations set blobs and implement _select and _insert."""

    package = "simsuite-repository"
    blobs: BlobStore

    @abstractmethod
    def _select(self, table: str, sql: str, params: list) -> list[dict[str, Any]]:
        """SELECT with {table} for the table and %s per parameter, rows with Python types like psycopg."""

    @abstractmethod
    def _insert(self, rows: dict[str, list[dict[str, Any]]]) -> None:
        """Inserts the rows per table in this order, existing keys stay unchanged."""

    def _cells(self, sql: str, params: list) -> list[dict[str, Any]]:
        return self._select("cells", f"SELECT {SELECT} FROM {{table}} WHERE {sql} ORDER BY created, cell_id", params)

    def add(self, cell: ReadableCell) -> str:
        """accepted: upload missing blobs, then rows in blobs, last in cells. rejected: only the row."""
        meta = cell.meta
        if meta.status is None:
            raise ValueError("add requires meta.status accepted or rejected")
        if self._cells("cell_id = %s", [meta.cell_id]):
            return meta.cell_id
        values = {k: (v, fd) for k, v, fd in walk(cell) if v is not None}
        texts = {k: v for k, (v, _) in values.items() if isinstance(v, str)}
        blobs = []
        if meta.status == "accepted":
            arrays = {meta.field_hashes[k]: (v, fd) for k, (v, fd) in values.items() if k not in texts}
            for h in set(arrays) - set(self._blobs(list(arrays))):
                v, fd = arrays[h]
                a = v.get() if isinstance(v, Lazy) else np.asarray(v)
                file_id = self.blobs.upload(encode(a, fd.metadata["unit"]), h)
                blobs.append({"hash": h, "dtype": "str" if a.dtype.kind == "U" else a.dtype.name, "unit": fd.metadata["unit"],
                              "shape": list(a.shape), "nbytes": a.nbytes, "file_id": file_id,
                              "created": datetime.now(UTC).isoformat(timespec="seconds")})
        self._insert({"blobs": blobs, "cells": [asdict(meta) | {"texts": texts or None}]})
        return meta.cell_id

    def _blobs(self, hashes: list[str]) -> dict[str, dict[str, Any]]:
        """Rows in blobs per hash, missing hashes are missing in the result."""
        if not hashes:
            return {}
        sql = f"SELECT hash, file_id, shape FROM {{table}} WHERE hash IN ({marks(len(hashes))})"
        return {r["hash"]: r for r in self._select("blobs", sql, hashes)}

    def get(self, cell_id: str) -> Cell:
        """Loads lazily: fields as Lazy through BlobFieldSource, strings from texts."""
        cell_id = self.resolve(cell_id)
        row = self._cells("cell_id = %s", [cell_id])[0]
        if row["status"] != "accepted":
            raise KeyError(f"{cell_id} is {row['status']}, query returns its data")
        texts = row["texts"] or {}
        hashes = {k: h for k, h in row["field_hashes"].items() if k not in texts}
        blobs = self._blobs(list(hashes.values()))
        source = BlobFieldSource(self.blobs, {k: blobs[h]["file_id"] for k, h in hashes.items()},
                                 {k: tuple(blobs[h]["shape"]) for k, h in hashes.items()})
        values = {k: Lazy(source, k, h) for k, h in hashes.items()} | texts
        return assemble(values, meta_of(row), source)

    def query(self, where: list[str]) -> list[Meta]:
        """["spec.name=PC", "properties.rho>1.18"], empty = all, sorted by created."""
        return [Meta(**meta_of(r)) for r in self._cells(*where_sql(where))]

    def history(self, cell_id: str) -> list[Meta]:
        """Chain over parent_id, newest first, ends at None or at the first ancestor outside the database."""
        chain, next_id = [], self.resolve(cell_id)
        while next_id and (rows := self._cells("cell_id = %s", [next_id])):
            chain.append(Meta(**meta_of(rows[0])))
            next_id = rows[0]["parent_id"]
        return chain

    def resolve(self, cell_id: str) -> str:
        """Full ID from a unique prefix of at least 8 characters."""
        if len(cell_id) < 8:
            raise ValueError(f"ID {cell_id!r} is shorter than 8 characters")
        if not re.fullmatch(r"[0-9a-f]+", cell_id):
            raise KeyError(f"no cell with ID {cell_id!r}")
        hits = [r["cell_id"] for r in self._select("cells", "SELECT cell_id FROM {table} WHERE cell_id LIKE %s", [cell_id + "%"])]
        if len(hits) != 1:
            raise KeyError(f"ID {cell_id!r}: {'no cell' if not hits else f'ambiguous, matches {hits}'}")
        return hits[0]
